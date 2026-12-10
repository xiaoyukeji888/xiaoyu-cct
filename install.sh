#!/usr/bin/env bash
set -euo pipefail
die() { printf '%s\n' "$*" >&2; exit 1; }
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
for tool in curl jq sha256sum ha find awk cp rm mktemp; do
  command -v "$tool" >/dev/null || die "缺少 $tool，请在 HA Terminal 运行。"
done

# Verify the entire package and require every file to be covered before any deployment.
[[ -s "$src/SHA256SUMS.txt" ]] || die '缺少完整 SHA256SUMS.txt；未改变现有文件。'
awk 'length($1)!=64 || $1~/[^0-9a-fA-F]/ || substr($0,65,2)!="  " {exit 1}
  {p=substr($0,67); if(p=="" || p~/^\// || p~/(^|\/)\.\.(\/|$)/ || p~/\\/) exit 1}' \
  "$src/SHA256SUMS.txt" || die '校验清单格式或路径无效；未改变现有文件。'
[[ -z $(find "$src" -type l -print -quit) ]] || die '安装包包含符号链接，停止安装。'
while IFS= read -r -d '' file; do
  [[ "$file" == "$src/SHA256SUMS.txt" ]] && continue
  relative=${file#"$src/"}
  awk -v wanted="$relative" 'substr($0,67)==wanted {n++} END {exit(n!=1)}' \
    "$src/SHA256SUMS.txt" || die "校验清单未唯一覆盖 $relative；未改变现有文件。"
done < <(find "$src" -type f -print0)
(cd "$src" && sha256sum -c SHA256SUMS.txt) || die 'SHA256 校验失败；未改变现有文件。'
component="$src/custom_components/xiaoyu_cct"
[[ -f "$component/manifest.json" && -f "$src/matter-server/register-cct-v1.5.5.mjs" &&
   -f "$src/matter-server/xiaoyu-cct-model.mjs" ]] || die '完整 CCT 安装文件缺失。'
jq -e '.domain == "xiaoyu_cct" and .version == "0.1.3"' "$component/manifest.json" >/dev/null ||
  die '安装包不是 Xiaoyu CCT 0.1.3；未改变现有文件。'

ha_dir=/homeassistant
[[ -f "$ha_dir/configuration.yaml" ]] || ha_dir=/config
[[ -f "$ha_dir/configuration.yaml" ]] || die '找不到 HA 配置目录。'
addons=/addon_configs
[[ -d "$addons/core_matter_server" ]] || addons=/app_configs
ms_dir="$addons/core_matter_server"
[[ -d "$ms_dir" ]] || die '找不到 Matter Server 应用配置目录。'
token=${SUPERVISOR_TOKEN:-${HASSIO_TOKEN:-}}
[[ -n "$token" ]] || die 'Terminal 缺少 Supervisor 权限。'
api() { curl -fsS --max-time 30 -H "Authorization: Bearer $token" "$@"; }
ms_api=http://supervisor/addons/core_matter_server
info=$(api "$ms_api/info") || die '无法读取 Matter Server 配置；未改变现有文件。'
jq -e '.result == "ok" and .data.version == "9.3.0"
  and (.data.options | type == "object" and length > 0)
  and (.data.options.beta != true)
  and ((.data.options.matter_server_version // "") | . == "" or . == "1.5.5")
  and ((.data.options.matter_server_env_vars // []) | type == "array" and all(.[]; type == "string"))' \
  <<<"$info" >/dev/null || die '此包仅适配 Matter Server 应用9.3.0 / Server1.5.5及完整配置；未改变现有文件。'
ha_dest="$ha_dir/custom_components/xiaoyu_cct"
ms_dest="$ms_dir/xiaoyu-cct"
for dest in "$ha_dest" "$ms_dest"; do
  [[ ! -L "$dest" && ( ! -e "$dest" || -d "$dest" ) ]] || die "目标不是普通目录：$dest"
done
[[ $(jq '[.data.options.matter_server_env_vars[]? | select(startswith("NODE_OPTIONS="))] | length' <<<"$info") -le 1 ]] ||
  die 'NODE_OPTIONS 存在多条，请先合并；未改变现有文件。'

backup=$(mktemp -d "$ms_dir/.xiaoyu-cct-backup.XXXXXX")
deploy_id="cct-${backup##*.}"
marker="Xiaoyu CCT cluster ready $deploy_id"
jq '{options: .data.options}' <<<"$info" > "$backup/options-before.json"
printf '%s\n' "$deploy_id" > "$backup/deployment-id.txt"
jq --arg item '--import=/config/xiaoyu-cct/register-cct-v1.5.5.mjs' --arg id "$deploy_id" '
  def cct_imports:
    "(^|[[:space:]])--import=/config/(xiaoyu-cct/)?register-cct-v1[.]5[.]5[.]mjs(?=$|[[:space:]])";
  .options.matter_server_env_vars |= ((. // []) |
    if any(.[]; startswith("NODE_OPTIONS=")) then
      map(if startswith("NODE_OPTIONS=") then
        (ltrimstr("NODE_OPTIONS=") | gsub(cct_imports; "") | sub("[[:space:]]+$"; "")) as $options |
        "NODE_OPTIONS=" + (if $options == "" then $item else $options + " " + $item end)
        else . end)
    else . + ["NODE_OPTIONS=" + $item] end |
    map(select(startswith("XIAOYU_CCT_DEPLOYMENT_ID=") | not)) + ["XIAOYU_CCT_DEPLOYMENT_ID=" + $id])
' "$backup/options-before.json" > "$backup/options-after.json"
had_ha=false; had_ms=false
if [[ -d "$ha_dest" ]]; then cp -a "$ha_dest" "$backup/ha-before"; had_ha=true; fi
if [[ -d "$ms_dest" ]]; then cp -a "$ms_dest" "$backup/ms-before"; had_ms=true; fi
cp -a "$component" "$backup/ha-new"
mkdir "$backup/ms-new"
cp "$src/matter-server/"*.mjs "$backup/ms-new/"

files_changed=false; options_attempted=false; restart_attempted=false; committed=false
rollback() {
  local result=$?
  trap - EXIT INT TERM
  if [[ "$result" -ne 0 && "$committed" != true ]]; then
    set +e
    printf '安装未完成，正在恢复本次 CCT 文件和原配置。备份：%s\n' "$backup" >&2
    if [[ "$files_changed" == true ]]; then
      rm -rf -- "$ha_dest" "$ms_dest"
      if [[ "$had_ha" == true ]]; then cp -a "$backup/ha-before" "$ha_dest" || printf '警告：HA CCT 文件恢复失败。\n' >&2; fi
      if [[ "$had_ms" == true ]]; then cp -a "$backup/ms-before" "$ms_dest" || printf '警告：Server CCT 文件恢复失败。\n' >&2; fi
    fi
    if [[ "$options_attempted" == true ]]; then
      if api -H 'Content-Type: application/json' --data-binary @"$backup/options-before.json" \
        "$ms_api/options" | jq -e '.result == "ok"' >/dev/null; then
        api "$ms_api/info" | jq -e --slurpfile old "$backup/options-before.json" \
          '.result == "ok" and .data.options == $old[0].options' >/dev/null ||
          printf '警告：原配置恢复读回未确认，请保留备份检查。\n' >&2
      else
        printf '警告：原配置恢复 API 失败，请保留备份检查。\n' >&2
      fi
    fi
    if [[ "$restart_attempted" == true ]]; then
      ha apps restart core_matter_server || printf '警告：恢复后的 Matter Server 重启未确认。\n' >&2
    fi
  fi
  exit "$result"
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$ha_dir/custom_components"
files_changed=true
rm -rf -- "$ha_dest" "$ms_dest"
cp -a "$backup/ha-new" "$ha_dest"
cp -a "$backup/ms-new" "$ms_dest"
options_attempted=true
api -H 'Content-Type: application/json' --data-binary @"$backup/options-after.json" \
  "$ms_api/options" | jq -e '.result == "ok"' >/dev/null || die 'Matter Server 配置保存失败。'
api "$ms_api/info" | jq -e --slurpfile expected "$backup/options-after.json" \
  '.result == "ok" and .data.options == $expected[0].options' >/dev/null || die 'Matter Server 配置保存读回不一致。'
printf '文件及原配置已备份在 %s\n' "$backup"
restart_attempted=true
ha apps restart core_matter_server
registered=false
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
  log=$(api "$ms_api/logs/latest" || true)
  if [[ "$log" == *"$marker"* ]]; then registered=true; break; fi
  sleep 5
done
[[ "$registered" == true ]] || die "未确认本次 CCT 注册标记 $deploy_id；尚未重启 HA Core。"
ha core check
committed=true
trap - EXIT INT TERM
ha core restart || die "CCT 已部署并验证，HA Core 重启未确认；备份：$backup。"
printf 'Xiaoyu CCT 0.1.3 已完整部署，HA Core 正在重启。LD2402及其他原配置保留。备份：%s\n' "$backup"

/** Matter Server v1.5.5 preload. Compatible with the separate LD2402 preload. */
import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import { pathToFileURL } from "node:url";
import { registerXiaoyuCct, XIAOYU_CCT_CLUSTER } from "./xiaoyu-cct-model.mjs";

const entry = process.argv[1];
if (entry && basename(entry) === "MatterServer.js") {
    try {
        const entryUrl = pathToFileURL(entry);
        const packageUrl = new URL("../../package.json", entryUrl);
        const { name, version } = JSON.parse(await readFile(packageUrl, "utf8"));
        if (name === "matter-server" && version === "1.5.5") {
            await import(new URL("./pre-init.js", entryUrl).href);
            const model = await import(new URL("../@matter/main/dist/esm/model.js", packageUrl).href);
            registerXiaoyuCct(model);
            if (!model.Matter.clusters.some(cluster => cluster.id === XIAOYU_CCT_CLUSTER)) {
                throw new Error("CCT cluster registration is absent");
            }
            console.info("Xiaoyu CCT cluster registered");
            const deployment = process.env.XIAOYU_CCT_DEPLOYMENT_ID;
            if (deployment && /^[A-Za-z0-9_-]{8,80}$/.test(deployment)) {
                console.info(`Xiaoyu CCT cluster ready ${deployment}`);
            }
        } else {
            console.info("Xiaoyu CCT preload skipped on this Matter Server version");
        }
    } catch (error) {
        console.warn("Xiaoyu CCT cluster was not loaded", error.message);
    }
}

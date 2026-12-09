/** Matter Server v1.5.5 preload. Compatible with the separate LD2402 preload. */
import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import { pathToFileURL } from "node:url";
import { registerXiaoyuCct } from "./xiaoyu-cct-model.mjs";

const entry = process.argv[1];
if (entry && basename(entry) === "MatterServer.js") {
    try {
        const entryUrl = pathToFileURL(entry);
        const packageUrl = new URL("../../package.json", entryUrl);
        const { name, version } = JSON.parse(await readFile(packageUrl, "utf8"));
        if (name === "matter-server" && version === "1.5.5") {
            await import(new URL("./pre-init.js", entryUrl).href);
            const model = await import(new URL("../@matter/main/dist/esm/model.js", packageUrl).href);
            if (registerXiaoyuCct(model)) console.info("Xiaoyu CCT cluster registered");
        } else {
            console.info("Xiaoyu CCT preload skipped on this Matter Server version");
        }
    } catch (error) {
        console.warn("Xiaoyu CCT cluster was not loaded", error.message);
    }
}

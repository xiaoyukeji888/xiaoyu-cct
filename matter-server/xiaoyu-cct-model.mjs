/** Register the Xiaoyu fade settings before the server builds its Matter cluster map. */
export const XIAOYU_CCT_CLUSTER = 0x115ffc02;

export function registerXiaoyuCct({ Matter, AttributeElement, ClusterElement }) {
    if (Matter.clusters.some(cluster => cluster.id === XIAOYU_CCT_CLUSTER)) return false;

    const names = ["FadeOnMilliseconds", "FadeOffMilliseconds",
                   "FadeLevelMilliseconds", "FadeColorTemperatureMilliseconds"];
    Matter.children.push(ClusterElement(
        { id: XIAOYU_CCT_CLUSTER, name: "XiaoyuCctSettings" },
        ...names.map((name, id) => AttributeElement({
            id, name, type: "uint16", constraint: "0 to 5000", access: "RW VM",
            conformance: id < 2 ? "O" : "M",
        })),
    ));
    return true;
}

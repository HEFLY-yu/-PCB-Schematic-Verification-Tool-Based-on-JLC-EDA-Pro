const uuids = await eda.dmt_Project.getAllProjectsUuid();
const infos = [];
for (const uuid of (uuids || []).slice(-5)) {
  infos.push(await eda.dmt_Project.getProjectInfo(uuid));
}
return { uuids, infos };

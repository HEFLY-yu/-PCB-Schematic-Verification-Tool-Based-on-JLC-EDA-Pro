await eda.dmt_Project.waitForReady();
const current = await eda.dmt_Project.getCurrentProjectInfo();
const allSchem = await eda.dmt_Schematic.getAllSchematicsInfo();
const allPages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
const allProjects = await eda.dmt_Project.getAllProjectsUuid();
return {
  currentKeys: Object.keys(current || {}),
  currentDataType: Array.isArray(current?.data) ? 'array' : typeof current?.data,
  currentDataLen: current?.data?.length,
  allSchem,
  allPages,
  allProjects,
};

// 在 lceda-pro 裸编辑器会话中创建一个真实的 .eprj3 工程 + 原理图。
// lceda-pro open --headless true
// lceda-pro invoke --session <id> --code-file tools/create_real_project.js

const stamp = Date.now();
const projectFriendlyName = 'SchemaGuard_RealTest_' + stamp;
const projectName = 'sgreal' + stamp;

const projectUuid = await eda.dmt_Project.createProject(
  projectFriendlyName,
  projectName,
  undefined,
  undefined,
  'SchemaGuard L3 CLI integration test',
);
if (!projectUuid) throw new Error('createProject failed');

await eda.dmt_Project.waitForReady();

const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error('openProject failed');
await eda.dmt_Project.waitForReady();

const schematicUuid = await eda.dmt_Schematic.createSchematic();
if (!schematicUuid) throw new Error('createSchematic failed');

await eda.dmt_Project.waitForReady();

const schematicInfo = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);
const projectInfo = await eda.dmt_Project.getProjectInfo(projectUuid);
const pages = (schematicInfo && schematicInfo.page) || [];
if (!pages.length) throw new Error('schematic has no page');

const tabId = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const saved = await eda.sch_Document.save();

return {
  ok: true,
  projectUuid,
  projectName,
  opened,
  projectInfo,
  schematicUuid,
  schematicInfo,
  saved,
};

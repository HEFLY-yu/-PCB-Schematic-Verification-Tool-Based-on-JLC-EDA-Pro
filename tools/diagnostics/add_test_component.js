// 在真实工程中添加一个系统库器件，用于验证 R10 官方网表交叉比对。

let pages = [];
for (let attempt = 0; attempt < 25; attempt++) {
  await eda.dmt_Project.waitForReady();
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (pages && pages.length) break;
  await new Promise((resolve) => setTimeout(resolve, 200));
}
if (!pages || !pages.length) throw new Error('未找到原理图图页');

const tabId = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
if (!tabId) throw new Error('openDocument failed');
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const devices = await eda.lib_Device.search('');
if (!devices || !devices.length) throw new Error('系统库器件搜索为空');

const comp = await eda.sch_PrimitiveComponent.create(
  devices[0],
  3000,
  3000,
  undefined,
  0,
  false,
  true,
  true,
);

await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });

return {
  ok: true,
  primitiveId: comp.getState_PrimitiveId(),
  designator: comp.getState_Designator(),
  deviceName: devices[0]?.name || devices[0]?.title || '',
  pinCount: (await comp.getAllPins()).length,
};

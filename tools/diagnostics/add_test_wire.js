// 连接 Q1 的 S1(2960,3015) 与 G1(2960,3005)，生成一条真实网络。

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

const wire = await eda.sch_PrimitiveWire.create([2960, 3015, 2960, 3005], 'SIG');
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });

return {
  ok: true,
  primitiveId: wire.getState_PrimitiveId(),
  net: wire.getState_Net(),
};

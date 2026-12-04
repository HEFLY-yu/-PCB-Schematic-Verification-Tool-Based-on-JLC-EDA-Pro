let pages = [];
for (let attempt = 0; attempt < 25; attempt++) {
  await eda.dmt_Project.waitForReady();
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (pages && pages.length) break;
  await new Promise((resolve) => setTimeout(resolve, 200));
}
const tabId = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const comp = await eda.sch_PrimitiveComponent.get('5987a40625f3e9d5');
const pins = await comp.getAllPins();
return {
  compId: comp.getState_PrimitiveId(),
  pins: pins.map((pin) => ({
    id: pin.getState_PrimitiveId ? pin.getState_PrimitiveId() : pin.id,
    keys: Object.keys(pin),
    json: JSON.stringify(pin).slice(0, 400),
  })),
};

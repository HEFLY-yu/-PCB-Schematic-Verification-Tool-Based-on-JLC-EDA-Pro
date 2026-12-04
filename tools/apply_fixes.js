/**
 * SchemaGuard L4 自动修复脚本。
 *
 * 由 schemaguard apply 通过 lceda-pro invoke --code-file 调用，
 * 修复项通过 --args '{"fixes":[...]}' 传入 __CLI__.args。
 *
 * 支持的 action：
 * - setNoConnect  : R01，把悬空引脚标记为 No-Connect
 * - setSupplierId : R07，为元件补立创编号
 */

const fixes = (__CLI__.args && __CLI__.args.fixes) || [];
if (!fixes.length) {
  return { ok: true, results: [], message: '没有可执行的修复项' };
}

// open 后工程树异步刷新，轮询直到能读到工程信息。
let info = {};
for (let attempt = 0; attempt < 25; attempt++) {
  await eda.dmt_Project.waitForReady();
  info = await eda.dmt_Project.getCurrentProjectInfo();
  if (info && info.uuid) break;
  await new Promise((resolve) => setTimeout(resolve, 200));
}
const projectId = info && info.uuid;
if (!projectId) throw new Error('无法获取当前工程 UUID');

// 建立 pageUuid -> { schematicName, pageName } 映射。
const pageByUuid = {};
for (const item of (info && info.data) || []) {
  for (const page of (item && item.page) || []) {
    if (page && page.uuid) {
      pageByUuid[page.uuid] = { schematicName: item.name, pageName: page.name };
    }
  }
  const schematic = item && item.schematic;
  if (schematic) {
    for (const page of schematic.page || []) {
      if (page && page.uuid) {
        pageByUuid[page.uuid] = { schematicName: schematic.name, pageName: page.name };
      }
    }
  }
}

// 画布 API 需要先打开对应图页。
const firstPageId = fixes[0].pageId || '';
const firstPage = pageByUuid[firstPageId];
if (!firstPage) throw new Error('无法定位修复项所在的原理图图页: ' + firstPageId);
const tabId = await eda.dmt_EditorControl.openDocument(firstPageId);
if (!tabId) throw new Error('openDocument failed');
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const results = [];
for (const fix of fixes) {
  try {
    if (fix.action === 'setNoConnect') {
      const page = pageByUuid[fix.pageId];
      if (!page) throw new Error('未找到图页 ' + fix.pageId);
      const response = await eda.sch_SourcePin.setNoConnect({
        projectId,
        schematicName: page.schematicName,
        pageName: page.pageName,
        primitiveId: fix.primitiveId,
        pinId: fix.pinId,
        noConnect: true,
      });
      const responseOk = response && response.ok !== false;
      results.push({
        ruleId: fix.ruleId,
        action: fix.action,
        ok: responseOk,
        primitiveId: fix.primitiveId,
        pinId: fix.pinId,
        response,
        error: responseOk ? undefined : (response && response.error),
      });
    } else if (fix.action === 'setSupplierId') {
      await eda.sch_PrimitiveComponent.modify(fix.primitiveId, {
        supplierId: fix.supplierId,
      });
      results.push({
        ruleId: fix.ruleId,
        action: fix.action,
        ok: true,
        primitiveId: fix.primitiveId,
        supplierId: fix.supplierId,
      });
    } else {
      results.push({
        ruleId: fix.ruleId,
        action: fix.action,
        ok: false,
        error: '不支持的修复动作',
      });
    }
  } catch (error) {
    results.push({
      ruleId: fix.ruleId,
      action: fix.action,
      ok: false,
      error: String(error && error.message ? error.message : error),
    });
  }
}

await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });

return {
  ok: true,
  applied: results.filter((item) => item.ok).length,
  failed: results.filter((item) => !item.ok).length,
  results,
};

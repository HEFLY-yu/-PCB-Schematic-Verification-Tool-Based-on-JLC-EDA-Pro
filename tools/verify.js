/**
 * SchemaGuard L3 桥接脚本：lceda-pro invoke --code-file tools/verify.js
 *
 * 官方 API 名称已按嘉立创EDA专业版文档核对；具体返回字段需在本地客户端实测。
 * 目标返回值：
 * {
 *   violations: <sch_Drc.check 结果>,
 *   netlist: <Protel2 网表文本>,
 *   bom: <CSV BOM 文本>,
 *   info: <当前工程信息>
 * }
 */

// lceda-pro invoke --code-file 期望的是 async 函数体，顶层 return 即为 invoke 的 value。
try {
  // open 返回后工程树可能仍在异步刷新，轮询等待图页出现。
  let pages = [];
  for (let attempt = 0; attempt < 25; attempt++) {
    await eda.dmt_Project.waitForReady();
    pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
    if (pages && pages.length) break;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  const pageUuid = pages && pages.length ? pages[0].uuid : '';
  if (!pageUuid) throw new Error('未在工程中找到原理图图页');

  const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
  if (!tabId) throw new Error('openDocument failed');
  await eda.dmt_EditorControl.waitForDocumentReady(tabId);

  await eda.sch_Document.save();
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });

  const violations = await eda.sch_Drc.check(true, false, true);

  const netlistHandle = await eda.sch_ManufactureData.getNetlistFile('SchemaGuard_NET', 'Protel2');
  const bomHandle = await eda.sch_ManufactureData.getBomFile('SchemaGuard_BOM', 'csv');

  const info = await eda.dmt_Project.getCurrentProjectInfo();

  return {
    ok: true,
    violations,
    netlist: netlistHandle && typeof netlistHandle.text === 'function' ? await netlistHandle.text() : String(netlistHandle || ''),
    bom: bomHandle && typeof bomHandle.text === 'function' ? await bomHandle.text() : String(bomHandle || ''),
    info
  };
} catch (error) {
  return {
    ok: false,
    error: String(error && error.stack ? error.stack : error)
  };
}

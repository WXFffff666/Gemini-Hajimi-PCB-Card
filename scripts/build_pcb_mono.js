const mm2mil = (mm) => mm / 0.0254;

// 1. 创建方案 B 工程 Gemini_Hajimi_Card_Mono_v1 (eprj3)
const projectName = 'Gemini_Hajimi_Card_Mono_v1_' + Math.floor(Date.now() / 1000);
const projectUuid = await eda.dmt_Project.createProject(
  projectName,
  undefined,
  undefined,
  undefined,
  'Gemini Hajimi Starlight Edition 60x90mm PCB Art Card (Purple Mask + Lead-Free HASL Monochrome)',
  undefined,
  'eprj3'
);
if (!projectUuid) throw new Error('createProject failed');

await new Promise((r) => eda.sys_Timer.setTimeoutTimer('wait-' + Math.random(), 1000, r));
const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error('openProject failed');
await eda.dmt_Project.waitForReady();

let pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
let pcbUuid;
if (pcbs && pcbs.length > 0) {
  pcbUuid = pcbs[0].uuid;
} else {
  await eda.dmt_Board.createBoard();
  await eda.dmt_Project.waitForReady();
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  pcbUuid = pcbs?.[0]?.uuid || (await eda.dmt_Pcb.createPcb());
  await eda.dmt_Project.waitForReady();
}
if (!pcbUuid) throw new Error('createPcb failed');

const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
if (!tabId) throw new Error('openDocument failed');
await eda.dmt_EditorControl.waitForDocumentReady(tabId);
await eda.pcb_Document.setCanvasOrigin(0, 0);

// 2. 绘制 60mm x 90mm R3.0mm 闭合板框 (层 11: BOARD_OUTLINE)
const bw = mm2mil(60.0);
const bh = mm2mil(90.0);
const br = mm2mil(3.0);
const outlinePoly = eda.pcb_MathPolygon.createPolygon(['R', -bw / 2, bh / 2, bw, bh, 0, br]);
const outline = await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, mm2mil(0.2), true);

// 3. 放置 4 个四角多层通孔装饰环 (层 12: MULTI, 孔径 3.0mm, 外径 5.0mm)
const hx = mm2mil(24.0);
const hy = mm2mil(39.0);
const padDia = mm2mil(5.0);
const drillDia = mm2mil(3.0);
for (const [num, px, py] of [
  ['H1', -hx, hy],
  ['H2', hx, hy],
  ['H3', -hx, -hy],
  ['H4', hx, -hy],
]) {
  await eda.pcb_PrimitivePad.create(
    12,
    num,
    px,
    py,
    0,
    ['ELLIPSE', padDia, padDia],
    '',
    ['ROUND', drillDia],
    0,
    0,
    0,
    true,
    0,
    undefined,
    null,
    null,
    true
  );
}

// 4. 矢量化导入 6 个单色图层 (61mm x 91mm 居中)
const iw = mm2mil(61.0);
const ih = mm2mil(91.0);
const topLeftX = -iw / 2;
const topLeftY = ih / 2;

const layerSpecs = [
  { file: 'D:/Works/output/mono_layers/front_copper.png', layer: 1, mirror: false, name: 'front_copper' },
  { file: 'D:/Works/output/mono_layers/front_soldermask.png', layer: 5, mirror: false, name: 'front_soldermask' },
  { file: 'D:/Works/output/mono_layers/front_silkscreen.png', layer: 3, mirror: false, name: 'front_silkscreen' },
  { file: 'D:/Works/output/mono_layers/back_copper.png', layer: 2, mirror: true, name: 'back_copper' },
  { file: 'D:/Works/output/mono_layers/back_soldermask.png', layer: 6, mirror: true, name: 'back_soldermask' },
  { file: 'D:/Works/output/mono_layers/back_silkscreen.png', layer: 4, mirror: true, name: 'back_silkscreen' },
];

const createdLayers = {};
for (const spec of layerSpecs) {
  const f = await eda.sys_FileSystem.readFileFromFileSystem(spec.file);
  if (!f) throw new Error('read failed: ' + spec.file);
  const cpoly = await eda.pcb_MathPolygon.convertImageToComplexPolygon(
    f,
    iw,
    ih,
    0.2,
    0.2,
    0.4,
    1.0,
    true,
    false
  );
  const imgPrim = await eda.pcb_PrimitiveImage.create(
    topLeftX,
    topLeftY,
    cpoly,
    spec.layer,
    iw,
    ih,
    0,
    spec.mirror,
    true
  );
  createdLayers[spec.name] = imgPrim ? imgPrim.getState_PrimitiveId() : null;
}

// 5. 背面右下角 JLCJLCJLCJLC 指定客编占位 (层 4: BOTTOM_SILKSCREEN)
const custText = await eda.pcb_PrimitiveString.create(
  4,
  mm2mil(16.0),
  mm2mil(-41.5),
  'JLCJLCJLCJLC',
  'default',
  mm2mil(1.0),
  mm2mil(0.15),
  5,
  0,
  false,
  0,
  true,
  true
);

await eda.pcb_Document.zoomToBoardOutline();
await eda.pcb_Document.save();

// 6. 运行 DRC 检查
const drcDetails = await eda.pcb_Drc.check(true, false, true);
const drcPassed = await eda.pcb_Drc.check(true, false, false);

// 7. 导出 .epro2 与画布预览
const info = await eda.dmt_Project.getCurrentProjectInfo();
const eproFile = await eda.sys_FileManager.getProjectFileByProjectUuid(info.uuid, 'Gemini_Hajimi_Card_Mono_v1');
if (eproFile) {
  await eda.sys_FileSystem.saveFileToFileSystem('D:/Works/output/Gemini_Hajimi_Card_Mono_v1.epro2', eproFile);
}
const previewFile = await eda.dmt_EditorControl.getCurrentRenderedAreaImage();
if (previewFile) {
  await eda.sys_FileSystem.saveFileToFileSystem('D:/Works/output/eda_mono_canvas_preview.png', previewFile);
}

return {
  projectUuid,
  projName: info?.friendlyName || null,
  outlineId: outline ? outline.getState_PrimitiveId() : null,
  createdLayers,
  custTextId: custText ? custText.getState_PrimitiveId() : null,
  drcPassed,
  drcViolationCount: Array.isArray(drcDetails) ? drcDetails.length : -1,
  drcDetails
};

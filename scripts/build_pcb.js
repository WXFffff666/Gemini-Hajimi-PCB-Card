const mm2mil = (mm) => mm / 0.0254;

const fileToDataUrl = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('FileReader failed'));
    reader.readAsDataURL(file);
  });

// 1. 创建空白工程 Gemini_Hajimi_Card_v1 (eprj3)
const projectName = 'Gemini_Hajimi_Card_v1_' + Math.floor(Date.now() / 1000);
const projectUuid = await eda.dmt_Project.createProject(
  projectName,
  undefined,
  undefined,
  undefined,
  'Gemini Hajimi Starlight Edition 60x90mm PCB Art Card (Color Silkscreen)',
  undefined,
  'eprj3'
);
if (!projectUuid) throw new Error('createProject failed');

await new Promise((r) => eda.sys_Timer.setTimeoutTimer('wait-' + Math.random(), 1000, r));
const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error('openProject failed');
await eda.dmt_Project.waitForReady();

// 2. 获取或创建 PCB
let pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
let pcbUuid;
if (pcbs && pcbs.length > 0) {
  pcbUuid = pcbs[0].uuid;
} else {
  const boardName = await eda.dmt_Board.createBoard();
  await eda.dmt_Project.waitForReady();
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  if (pcbs && pcbs.length > 0) {
    pcbUuid = pcbs[0].uuid;
  } else {
    pcbUuid = await eda.dmt_Pcb.createPcb();
    await eda.dmt_Project.waitForReady();
  }
}
if (!pcbUuid) throw new Error('createPcb failed');

// 打开 PCB 文档并等待就绪
const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
if (!tabId) throw new Error('openDocument failed');
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

// 设置画布原点为 (0, 0)
await eda.pcb_Document.setCanvasOrigin(0, 0);

// 3. 绘制 60mm x 90mm R3.0mm 闭合板框 (层 11: BOARD_OUTLINE)
const bw = mm2mil(60.0);
const bh = mm2mil(90.0);
const br = mm2mil(3.0);
const outlinePoly = eda.pcb_MathPolygon.createPolygon(['R', -bw / 2, -bh / 2, bw, bh, 0, br]);
const outline = await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, mm2mil(0.2), true);

// 4. 放置 4 个四角多层通孔装饰环 (层 12: MULTI, 孔径 3.0mm, 外径 5.0mm)
const hx = mm2mil(24.0);
const hy = mm2mil(39.0);
const padDia = mm2mil(5.0);
const drillDia = mm2mil(3.0);
const holeCoords = [
  ['H1', -hx, hy],
  ['H2', hx, hy],
  ['H3', -hx, -hy],
  ['H4', hx, -hy],
];
const pads = [];
for (const [num, px, py] of holeCoords) {
  const p = await eda.pcb_PrimitivePad.create(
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
  pads.push(p ? p.getState_PrimitiveId() : null);
}

// 5. 读取 600DPI PNG 并放置正反面彩色丝印图像 (61mm x 91mm, 居中于 (0, 0))
const frontFile = await eda.sys_FileSystem.readFileFromFileSystem('D:/Works/output/front_600dpi.png');
if (!frontFile) throw new Error('read front_600dpi.png failed');
const backFile = await eda.sys_FileSystem.readFileFromFileSystem('D:/Works/output/back_600dpi.png');
if (!backFile) throw new Error('read back_600dpi.png failed');

const frontImgData = await fileToDataUrl(frontFile);
const backImgData = await fileToDataUrl(backFile);

const iw = mm2mil(61.0);
const ih = mm2mil(91.0);
const topLeftX = -iw / 2;
const topLeftY = ih / 2;

// 顶层丝印层 (3)
const frontObj = await eda.pcb_PrimitiveObject.create(
  3,
  topLeftX,
  topLeftY,
  frontImgData,
  iw,
  ih,
  0,
  false,
  'front_600dpi.png',
  true
);

// 底层丝印层 (4)
const backObj = await eda.pcb_PrimitiveObject.create(
  4,
  topLeftX,
  topLeftY,
  backImgData,
  iw,
  ih,
  0,
  false,
  'back_600dpi.png',
  true
);

// 6. 在背面右下角不起眼处放置 JLCJLCJLCJLC 指定客编占位丝印 (层 4: BOTTOM_SILKSCREEN)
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

// 缩放到板框并保存
await eda.pcb_Document.zoomToBoardOutline();
await eda.pcb_Document.save();

// 7. 运行 DRC 检查
const drcDetails = await eda.pcb_Drc.check(true, false, true);
const drcPassed = await eda.pcb_Drc.check(true, false, false);

const projInfo = await eda.dmt_Project.getCurrentProjectInfo();

return {
  projectUuid,
  pcbUuid,
  projInfo,
  outlineId: outline ? outline.getState_PrimitiveId() : null,
  padIds: pads,
  frontImgId: frontObj ? frontObj.getState_PrimitiveId() : null,
  backImgId: backObj ? backObj.getState_PrimitiveId() : null,
  custTextId: custText ? custText.getState_PrimitiveId() : null,
  drcPassed,
  drcViolationCount: Array.isArray(drcDetails) ? drcDetails.length : -1,
  drcDetails
};

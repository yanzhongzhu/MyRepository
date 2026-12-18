/* 复合材料录单提取逻辑自测：node selftest.js */
var E = require("./extract.js");

var pass = 0, fail = 0;
function ok(name, cond, extra) {
  if (cond) { pass++; console.log("  ✓ " + name); }
  else { fail++; console.log("  ✗ " + name + (extra ? "  -> " + extra : "")); }
}

// 模拟原通知单：第1个表格是基本信息（标签在列0，值在列1/列3），第2个表格是产品表
var infoTable = [
  ["客户名:", "某某复合材料公司", "", ""],
  ["通知单号:", "TZ202412001", "", ""],
  ["交货单号:", "JH202412001", "", ""],
  ["", "", "订单号：", "DD202412001"],
  ["备注", "加急", "", ""],
  ["送货地点", "重庆某仓库", "", ""],
  ["制 单 员", "张三", "", ""],
  ["", "", "", "", "", "计划发货日期", "2024-12-20"],
  ["", "", "", "", "", "要求到货日期", "2024-12-25"]
];

var productTable = [
  ["标题行", "", "", "", "", "", ""],
  ["序号", "产品名称", "规格型号", "要求发货量", "库房", "重量（Kgs）", "包装方式"],
  ["1", "碳纤维布", "T300-3K", "1200", "A库", "1180", "纸箱"],
  ["2", "环氧树脂", "E-51", "", "B库", "800", "桶装"],
  ["3", "玻璃纤维", "ECT-200", "0", "A库", "500", "编织袋"],
  ["进仓编号", "ABC123", "", "", "", "", ""],
  ["唛头", "MARK", "", "", "", "", ""]
];

console.log("\n== 1. 基本信息提取 ==");
var info = E.extractBasicInfo([infoTable, productTable]);
ok("客户名", info["客户名"] === "某某复合材料公司", info["客户名"]);
ok("通知单号", info["通知单号"] === "TZ202412001", info["通知单号"]);
ok("交货单号", info["交货单号"] === "JH202412001", info["交货单号"]);
ok("订单号(列3/2)", info["订单号"] === "DD202412001", info["订单号"]);
ok("备注", info["备注"] === "加急", info["备注"]);
ok("送货地点", info["送货地点"] === "重庆某仓库", info["送货地点"]);
ok("制单员", info["制单员"] === "张三", info["制单员"]);
ok("计划发货日期(列6/5)", info["计划发货日期"] === "2024-12-20", info["计划发货日期"]);
ok("要求到货日期(列6/5)", info["要求到货日期"] === "2024-12-25", info["要求到货日期"]);

console.log("\n== 2. 产品表提取 ==");
var prods = E.extractProductDataFromTable(productTable);
ok("提取3条产品", prods.length === 3, "len=" + prods.length);
ok("产品1名称", prods[0]["产品名称"] === "碳纤维布", prods[0]["产品名称"]);
ok("产品1规格", prods[0]["规格型号"] === "T300-3K", prods[0]["规格型号"]);
ok("产品1库房", prods[0]["库房"] === "A库", prods[0]["库房"]);
ok("产品1包装", prods[0]["包装方式代码"] === "纸箱", prods[0]["包装方式代码"]);
ok("进仓编号/唛头被截断", !prods.some(function (p) { return String(p["产品名称"]).indexOf("进仓") >= 0 || String(p["产品名称"]).indexOf("唛头") >= 0; }));

console.log("\n== 3. 重量来源判断（核心逻辑）==");
ok("产品1 重量取要求发货量1200", prods[0]["重量（Kgs）"] === "1200" && prods[0]["重量来源"] === "要求发货量", JSON.stringify(prods[0]));
ok("产品2 要求发货量空→取重量列800", prods[1]["重量（Kgs）"] === "800" && prods[1]["重量来源"] === "重量列", JSON.stringify(prods[1]));
// 注意：原脚本“重量来源”只看要求发货量单元格是否非空（"0"也算非空），故来源标记为“要求发货量”，但取值会跳过0改用重量列
ok("产品3 要求发货量=0→实际取重量列500", prods[2]["重量（Kgs）"] === "500", JSON.stringify(prods[2]));
ok("产品3 来源标记=要求发货量(非空即算)", prods[2]["重量来源"] === "要求发货量", JSON.stringify(prods[2]));

console.log("\n== 4. 整文档合并 ==");
var recs = E.extractDocument([infoTable, productTable], "通知单1.docx");
ok("3条记录", recs.length === 3, "len=" + recs.length);
ok("基本信息带入每条", recs[0]["客户名"] === "某某复合材料公司" && recs[2]["通知单号"] === "TZ202412001");
ok("来源文件正确", recs.every(function (r) { return r["来源文件"] === "通知单1.docx"; }));

console.log("\n== 5. 导出列 ==");
ok("15列", E.COLUMNS.length === 15, "len=" + E.COLUMNS.length);
ok("含关键列", ["客户名", "产品名称", "重量（Kgs）", "来源文件"].every(function (c) { return E.COLUMNS.indexOf(c) >= 0; }));

console.log("\n== 6. 边界 ==");
ok("空表格不崩", E.extractProductDataFromTable([]).length === 0);
ok("短表格不崩(<6行)", E.extractProductDataFromTable([["a"], ["b"]]).length === 0);
var manyTablesRecs = E.extractDocument([infoTable, productTable, productTable], "x.docx");
ok("多产品表格累加", manyTablesRecs.length === 6, "len=" + manyTablesRecs.length);

console.log("\n========== 结果：" + pass + " 通过 / " + fail + " 失败 ==========");
process.exit(fail ? 1 : 0);

/* 端到端：读真实 .doc(实为RTF) → 解析表格 → 提取字段。node e2e_test.js [文件路径] */
var fs = require("fs");
var RTF = require("./rtf.js");
var E = require("./extract.js");

var file = process.argv[2] || "E:/系统默认地址/文档/xwechat_files/wxid_8fpwx5cgesod22_e394/temp/RWTemp/2026-12/f2f7e0542cf363d48d4f441b9297caef/20261210061发货签收单.doc";
var buf = fs.readFileSync(file);
var text = buf.toString("latin1"); // RTF 是 8 位文本

console.log("== RTF 识别 ==");
console.log("  文件头:", JSON.stringify(text.slice(0, 12)));
console.log("  是否RTF:", /^\{\\rtf/.test(text));

var tables = RTF.rtfToTables(text);
console.log("\n== 解析出的表格 ==");
console.log("  表数:", tables.length, " 行数:", tables[0] ? tables[0].length : 0);
if (tables[0]) tables[0].slice(0, 8).forEach(function (r, i) { console.log("  " + i + ": " + r.join(" | ")); });

var info = E.extractBasicInfo(tables);
console.log("\n== 基本信息 ==");
Object.keys(info).forEach(function (k) { console.log("  " + k + ": " + JSON.stringify(info[k])); });

var recs = E.extractDocument(tables, require("path").basename(file));
console.log("\n== 提取的产品记录 ==");
console.log("  记录数:", recs.length);
recs.forEach(function (r, i) {
  console.log("  --- 记录 " + (i + 1) + " ---");
  console.log("  产品名称:", r["产品名称"], "| 规格型号:", r["规格型号"]);
  console.log("  要求发货量/重量:", r["重量（Kgs）"], "| 库房:", r["库房"], "| 包装:", r["包装方式代码"]);
  console.log("  客户名:", r["客户名"], "| 通知单号:", r["通知单号"], "| 司机/制单员:", r["制单员"]);
  console.log("  计划发货:", r["计划发货日期"], "| 要求到货:", r["要求到货日期"], "| 送货地点:", r["送货地点"]);
});

console.log("\n== 关键断言 ==");
var pass = 0, fail = 0;
function ok(n, c) { if (c) { pass++; console.log("  ✓ " + n); } else { fail++; console.log("  ✗ " + n); } }
ok("识别为RTF", /^\{\\rtf/.test(text));
ok("客户名正确", info["客户名"].indexOf("大连汇嘉") >= 0);
ok("通知单号正确", info["通知单号"] === "20261210061");
ok("订单号提取(修复固定列bug)", !!info["订单号"]);
ok("计划发货日期提取(修复固定列bug)", info["计划发货日期"] === "2026-12-11");
ok("要求到货日期提取(修复固定列bug)", info["要求到货日期"] === "2026-12-13");
ok("制单员提取", info["制单员"] === "全莉");
ok("送货地点提取", info["送货地点"].indexOf("泰安") >= 0);
ok("提取到产品", recs.length >= 1 && recs[0]["产品名称"].indexOf("直接纱") >= 0);
ok("重量取要求发货量32000", recs[0] && String(recs[0]["重量（Kgs）"]).indexOf("32000") >= 0);
console.log("\n========== " + pass + " 通过 / " + fail + " 失败 ==========");
process.exit(fail ? 1 : 0);

/* 核心合并逻辑自测：node selftest.js */
var XLSX = require("./vendor/xlsx.full.min.js");
global.XLSX = XLSX;
var Core = require("./core.js");

var pass = 0, fail = 0;
function ok(name, cond, extra) {
  if (cond) { pass++; console.log("  ✓ " + name); }
  else { fail++; console.log("  ✗ " + name + (extra ? "  -> " + extra : "")); }
}
function toAB(buf){
  if (buf instanceof ArrayBuffer) return buf;
  if (buf.buffer instanceof ArrayBuffer) return buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  return new Uint8Array(buf).buffer;
}
function A2B(aoa, name, fmt) {
  var ws = XLSX.utils.aoa_to_sheet(aoa);
  var wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, "S1");
  return toAB(XLSX.write(wb, { bookType: fmt || "xlsx", type: "array" }));
}

console.log("\n== 1. 表头去重 + 按位置拼接 ==");
var b1 = { aoa: [["订单号","客户","金额"],["A001","张三",100],["A002","李四",200]] };
var b2 = { aoa: [["订单号","客户","金额"],["A003","王五",300]] };
var r1 = Core.mergeBlocks([b1,b2], { hasHeader:true, align:"pos", skipSubHeader:true });
ok("行数=1表头+3数据", r1.aoa.length===4, "got "+r1.aoa.length);
ok("表头只保留一份", JSON.stringify(r1.aoa[0])===JSON.stringify(["订单号","客户","金额"]));
ok("数据正确拼接", r1.aoa[3][0]==="A003" && r1.aoa[3][2]===300, JSON.stringify(r1.aoa[3]));
ok("跳过表头计数=1", r1.stats.skipped===1, "got "+r1.stats.skipped);

console.log("\n== 2. 按列名对齐（列顺序不同 / 缺列 / 多列）==");
var hb = { aoa: [["订单号","客户","金额"],["B001","赵六",50]] };
var hs = { aoa: [["客户","金额","订单号","备注"],["钱七",80,"B002","加急"]] };
var r2 = Core.mergeBlocks([hb,hs], { hasHeader:true, align:"name", skipSubHeader:true });
ok("基准列顺序不变", JSON.stringify(r2.aoa[0])===JSON.stringify(["订单号","客户","金额"]));
ok("乱序列被正确映射", r2.aoa[2][0]==="B002" && r2.aoa[2][1]==="钱七" && r2.aoa[2][2]===80, JSON.stringify(r2.aoa[2]));
ok("多余列被忽略", r2.aoa[2].length===3);

console.log("\n== 3. 不跳过后续表头（表头当数据）==");
var r3 = Core.mergeBlocks([b1,b2], { hasHeader:true, align:"pos", skipSubHeader:false });
ok("两块表头都在", r3.aoa.length===5 && r3.aoa[3][0]==="订单号", "len="+r3.aoa.length);

console.log("\n== 4. 无表头模式 ==");
var r4 = Core.mergeBlocks([{aoa:[[1,2],[3,4]]},{aoa:[[5,6]]}], { hasHeader:false });
ok("全部行拼接=3行", r4.aoa.length===3, "len="+r4.aoa.length);
ok("无表头 stats.rows=3", r4.stats.rows===3);

console.log("\n== 5. 空行过滤 + 列数对齐（无表头模式）==");
var r5 = Core.mergeBlocks([
  { aoa:[["a","b"],["1","2"],["",""]] },
  { aoa:[["3"]] }
], { hasHeader:false, align:"pos" });
ok("空行被过滤（剩3行）", r5.aoa.length===3, "len="+r5.aoa.length);
ok("短行补齐空串", r5.aoa[2][0]==="3" && r5.aoa[2][1]==="", JSON.stringify(r5.aoa[2]));

console.log("\n== 6. 解析真实 xlsx（Buffer→ArrayBuffer）==");
var ab1 = A2B([["ID","名称"],[1,"甲"],[2,"乙"]], "f1.xlsx");
var p1 = Core.parseWorkbook(ab1, { name:"f1.xlsx" });
ok("解析出1个工作表", p1.sheets.length===1);
ok("xlsx 数据正确", p1.sheets[0].aoa[2][1]==="乙", JSON.stringify(p1.sheets[0].aoa));

console.log("\n== 7. 解析 CSV（UTF-8 + BOM）==");
var csvText = "\ufeffID,名称\n1,甲\n2,乙";
var csvAb = new TextEncoder().encode(csvText).buffer;
var p2 = Core.parseWorkbook(csvAb, { name:"f.csv", encoding:"auto" });
ok("CSV 自动识别UTF-8", p2.kind==="csv" && p2.sheets[0].aoa[1][1]==="甲", JSON.stringify(p2.sheets[0].aoa));

console.log("\n== 8. 解析 CSV（GBK 编码）==");
// 用 iconv 不可用，直接构造 GBK 字节：中文“甲”=0xBC%D7, “乙”=0xD2%D2
var gbkBytes = new Uint8Array([0x49,0x44,0x2c,0xC3,0xFB,0x0A, 0x31,0x2c,0xBC,0xD7]); // ID,名\n1,甲
var p3 = Core.parseWorkbook(gbkBytes.buffer, { name:"g.csv", encoding:"gbk" });
ok("GBK 中文解码正确", p3.sheets[0].aoa[1][1]==="甲", JSON.stringify(p3.sheets[0].aoa));

console.log("\n== 9. 端到端：解析→合并→生成xlsx→再读回 ==");
var abA = A2B([["订单","金额"],["X1",10]], "a.xlsx");
var abB = A2B([["金额","订单"],[20,"X2"]], "b.xlsx");
var pa = Core.parseWorkbook(abA,{name:"a.xlsx"}).sheets;
var pb = Core.parseWorkbook(abB,{name:"b.xlsx"}).sheets;
var blocks = [{aoa:pa[0].aoa},{aoa:pb[0].aoa}];
var mr = Core.mergeBlocks(blocks,{hasHeader:true,align:"name",skipSubHeader:true});
var wb = Core.buildWorkbook(mr.aoa,"结果");
var outAb = toAB(XLSX.write(wb,{bookType:"xlsx",type:"array"}));
var back = Core.parseWorkbook(outAb,{name:"out.xlsx"}).sheets[0].aoa;
ok("回读行数=3", back.length===3, "len="+back.length);
ok("回读数据对齐正确", back[2][0]==="X2" && back[2][1]===20, JSON.stringify(back));

console.log("\n========== 结果："+pass+" 通过 / "+fail+" 失败 ==========");
process.exit(fail?1:0);

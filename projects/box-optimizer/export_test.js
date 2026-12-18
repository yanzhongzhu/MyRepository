/* 端到端：优化结果 -> 生成4表 Excel -> 回读验证。node export_test.js */
var XLSX = require("./vendor/xlsx.full.min.js");
var O = require("./optimizer.js");

// 模拟 index.html 导出逻辑（与页面一致）
function buildExport(best, result, W, V, rateVal) {
  function round1(x){ return Math.round(x*10)/10; }
  function round2(x){ return Math.round(x*100)/100; }
  var n=best.containerCount, totalW=best.totalWeight, totalV=best.totalVolume;
  var s1=[["箱号","货品组合","主要货品","主要货品数量","次要货品","次要货品数量","总件数","总重量(吨)","总体积(m³)","满载率(%)"]];
  best.results.forEach(function(r,i){
    var name2=r[1][1]>0?best.products[r[1][0]].name:"";
    s1.push([i+1, r[4], best.products[r[0][0]].name, r[0][1], name2, r[1][1]>0?r[1][1]:0,
      r[0][1]+r[1][1], round2(r[2]), round2(r[3]), round1(Math.min(r[2]/W*100,100))]);
  });
  var s2=[["货品名称","原始数量","装载数量","剩余数量","装载率(%)","单件重量(吨)","单件体积(m³)"]];
  best.products.forEach(function(p,i){
    var loaded=p.count-best.avail[i];
    s2.push([p.name, p.count, loaded, best.avail[i], p.count>0?round1(loaded/p.count*100):0, p.weight, p.volume]);
  });
  var s3=[["项目","数值"],["最佳优先级方案",best.name],["集装箱总数",n],["总装载重量(吨)",round2(totalW)],
    ["总装载体积(m³)",round2(totalV)],["重量限制(吨)",W],["体积限制(m³)",V],["满载率要求(%)",rateVal],
    ["货品剩余合计",best.totalRemaining],["平均满载率(%)",n?round1(totalW/(n*W)*100):0],
    ["平均体积利用率(%)",n?round1(totalV/(n*V)*100):0]];
  var s4=[["方案编号","优先级顺序","集装箱数量","总装载重量(吨)","剩余货品数量","是否最佳"]];
  result.schemes.forEach(function(s,i){
    s4.push([i+1,s.name,s.containerCount,round2(s.totalWeight),s.totalRemaining,s.totalRemaining===best.totalRemaining?"是":""]);
  });
  var wb=XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(s1), "最佳装载方案");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(s2), "剩余货品");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(s3), "汇总信息");
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(s4), "所有方案对比");
  return wb;
}

var pass=0, fail=0;
function ok(n,c,e){ if(c){pass++;console.log("  ✓ "+n);}else{fail++;console.log("  ✗ "+n+(e?" -> "+e:""));} }

var W=27,V=64,rate=0.99;
var ps=O.DEFAULT_PRODUCTS.map(function(p){return {name:p.name,weight:p.weight,volume:p.volume,count:2000};});
ps[3].count=8000;
var result=O.optimize(ps,W,V,rate);
var wb=buildExport(result.best,result,W,V,99);

console.log("\n== 导出工作簿结构 ==");
ok("4 个工作表", wb.SheetNames.length===4, wb.SheetNames.join(","));
ok("表名正确", wb.SheetNames.join("|")==="最佳装载方案|剩余货品|汇总信息|所有方案对比", wb.SheetNames.join("|"));

var s1=XLSX.utils.sheet_to_json(wb.Sheets["最佳装载方案"],{header:1});
ok("方案表行数=箱数+1", s1.length===result.best.containerCount+1, s1.length+" vs "+(result.best.containerCount+1));
ok("方案表10列", s1[0].length===10, s1[0].length);
ok("箱号连续", s1[1][0]===1 && s1[s1.length-1][0]===result.best.containerCount);

var s2=XLSX.utils.sheet_to_json(wb.Sheets["剩余货品"],{header:1});
ok("剩余表4货品+表头", s2.length===5, s2.length);
ok("装载+剩余=原始", s2[1][2]+s2[1][3]===s2[1][1], JSON.stringify(s2[1]));

var s3=XLSX.utils.sheet_to_json(wb.Sheets["汇总信息"],{header:1});
ok("汇总含体积利用率", s3.some(function(r){return String(r[0]).indexOf("体积利用率")>=0;}));

var s4=XLSX.utils.sheet_to_json(wb.Sheets["所有方案对比"],{header:1});
ok("对比表24方案+表头", s4.length===25, s4.length);
var bestMarks=s4.filter(function(r){return r[5]==="是";}).length;
ok("至少1个最佳标记（可并列）", bestMarks>=1, "marks="+bestMarks);
ok("所有最佳标记的方案剩余都=best剩余", s4.filter(function(r){return r[5]==="是";}).every(function(r){return r[4]===result.best.totalRemaining;}));

// 真正写出 xlsx 再读回
var buf=XLSX.write(wb,{bookType:"xlsx",type:"array"});
var ab=buf instanceof ArrayBuffer?buf:buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength);
var wb2=XLSX.read(ab,{type:"array"});
ok("xlsx 写出再读回 4 表", wb2.SheetNames.length===4);

console.log("\n========== 结果："+pass+" 通过 / "+fail+" 失败 ==========");
process.exit(fail?1:0);

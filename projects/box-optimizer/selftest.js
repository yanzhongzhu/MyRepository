/* 装箱优化核心算法自测：node selftest.js */
var O = require("./optimizer.js");

var pass = 0, fail = 0;
function ok(name, cond, extra) {
  if (cond) { pass++; console.log("  ✓ " + name); }
  else { fail++; console.log("  ✗ " + name + (extra ? "  -> " + extra : "")); }
}
function products(counts) {
  return O.DEFAULT_PRODUCTS.map(function (p, i) {
    return { name: p.name, weight: p.weight, volume: p.volume, count: counts[i] };
  });
}
// 找一箱能接近满载的参数：小郎酒单件 0.0076t/0.01m³，装满 27t 需约 3552 件(26.99t)
var W = 27, V = 64;

console.log("\n== 1. 24 种排列 ==");
var perms = O.permutations4();
ok("生成 24 种", perms.length === 24, "got " + perms.length);
ok("无重复", new Set(perms.map(function (p) { return p.join(""); })).size === 24);
ok("每项含1/2/3/4", perms.every(function (p) { return p.slice().sort().join("") === "1234"; }));

console.log("\n== 2. 单方案装载（小郎酒单品兜底）==");
var ps = products([0, 0, 0, 5000]);
var sch = O.runScheme(ps, W, V, 0.99, [1, 2, 3, 4]); // 1-4 无解，走兜底6 小郎酒单品
ok("产生了装箱结果", sch.results.length > 0, "len=" + sch.results.length);
ok("剩余货品非负", sch.avail.every(function (a) { return a >= 0; }), JSON.stringify(sch.avail));
var box0 = sch.results[0];
ok("sol 结构完整", box0.length === 5 && box0[0].length === 2 && box0[4] === "小郎酒单品", JSON.stringify(box0));
ok("单箱重量不超限", box0[2] <= W + 1e-9, "w=" + box0[2]);
ok("单箱体积不超限", box0[3] <= V + 1e-9, "v=" + box0[3]);
ok("单箱满载率达标", box0[2] / W >= 0.99 - 1e-9, "rate=" + (box0[2] / W));
ok("件数为正整数", box0[0][1] > 0 && box0[0][1] === Math.floor(box0[0][1]), "c=" + box0[0][1]);

console.log("\n== 3. 关键完善：货品重量动态读取（非硬编码）==");
// 小郎酒单品：件数受 int(W/weight) 限制。weight 翻倍则单箱件数减半。
var pA = products([0, 0, 0, 5000]);
var pB = products([0, 0, 0, 5000]); pB[3].weight = 0.0152; // 翻倍
var sA = O.runScheme(pA, W, V, 0.99, [1, 2, 3, 4]);
var sB = O.runScheme(pB, W, V, 0.99, [1, 2, 3, 4]);
ok("改重量后单箱件数变化", sA.results[0][0][1] !== sB.results[0][0][1],
   "orig=" + sA.results[0][0][1] + " new=" + sB.results[0][0][1]);
ok("新重量下满载仍达标", sB.results[0][2] / W >= 0.99 - 1e-9, "rate=" + (sB.results[0][2] / W));

console.log("\n== 4. 关键完善：货品体积动态读取（非硬编码）==");
// 小郎酒单品：件数受 int(V/volume) 限制。用较低满载率让体积限制生效时可对比件数。
var pC = products([0, 0, 0, 9000]);
var pD = products([0, 0, 0, 9000]); pD[3].volume = 0.02; // 翻倍，floor(64/0.02)=3200 < floor(64/0.01)=6400
var sC = O.runScheme(pC, W, V, 0.5, [1, 2, 3, 4]);
var sD = O.runScheme(pD, W, V, 0.5, [1, 2, 3, 4]);
ok("改体积后单箱件数变化", sC.results[0][0][1] !== sD.results[0][0][1],
   "orig=" + sC.results[0][0][1] + " new=" + sD.results[0][0][1]);

console.log("\n== 5. 24 方案优化 + 选剩余最少 ==");
var psAll = products([2000, 1500, 1200, 6000]);
var out = O.optimize(psAll, W, V, 0.99);
ok("跑满 24 方案", out.schemes.length === 24, "len=" + out.schemes.length);
var minRemain = Math.min.apply(null, out.schemes.map(function (s) { return s.totalRemaining; }));
ok("best 剩余=最小剩余", out.best.totalRemaining === minRemain,
   "best=" + out.best.totalRemaining + " min=" + minRemain);
ok("best 方案名非空", !!out.best.name, out.best.name);
ok("best 装箱数>0", out.best.containerCount > 0, "n=" + out.best.containerCount);
var progressCalls = 0;
O.optimize(psAll, W, V, 0.99, function () { progressCalls++; });
ok("进度回调 24 次", progressCalls === 24, "calls=" + progressCalls);

console.log("\n== 6. 输入校验 ==");
var bad = products([10, 10, 10, 10]); bad[0].weight = 0;
var threw = false; try { O.optimize(bad, W, V, 0.99); } catch (e) { threw = true; }
ok("重量<=0 抛错", threw);
threw = false; try { O.optimize(products([10,10,10,10]), W, V, 1.5); } catch (e) { threw = true; }
ok("满载率>1 抛错", threw);
threw = false; try { O.optimize(products([10,10,10]), W, V, 0.99); } catch (e) { threw = true; }
ok("货品不足4种 抛错", threw);

console.log("\n========== 结果：" + pass + " 通过 / " + fail + " 失败 ==========");
process.exit(fail ? 1 : 0);

/*!
 * optimizer.js —— 集装箱装载优化核心算法（纯计算，不依赖 DOM）
 * 复刻自 PySide6 桌面工具「郎酒装箱」，并做如下完善：
 *   1. 修复原代码把货品重量/体积硬编码（0.0095/0.032 等）的问题：
 *      全部改为从货品数据动态读取，改数据即刻生效。
 *   2. 9 类装载组合改为数据驱动，消除 4 段重复代码，逻辑与原版一致。
 *   3. 默认货品信息内置，可由界面覆盖。
 *
 * 在浏览器由 Worker 通过 importScripts 加载；在 Node 中可 require 做自测。
 */
(function (global) {
  "use strict";

  // 默认货品（顺序固定：0=T6 1=T8 2=顺品郎 3=小郎酒），件数由用户输入
  var DEFAULT_PRODUCTS = [
    { name: "42度郎牌特曲酒·T6 500mL 1*6", weight: 0.0095, volume: 0.032, count: 0 },
    { name: "42度郎牌特曲酒·T8 500mL 1*6", weight: 0.0099, volume: 0.033, count: 0 },
    { name: "45度顺品郎（金盖装）480mL1*12", weight: 0.0129, volume: 0.029, count: 0 },
    { name: "45度小郎酒（经典）2023版100mL 1*24", weight: 0.0076, volume: 0.01, count: 0 }
  ];

  // 9 类装载组合。i/j 为货品索引；单品 j=null。
  // 编号 1-4 参与 24 种排列；5-9 作为兜底依次尝试。
  var COMBOS = {
    1: { i: 0, j: 3, label: "T6+小郎酒" },
    2: { i: 0, j: 2, label: "T6+顺品郎" },
    3: { i: 1, j: 3, label: "T8+小郎酒" },
    4: { i: 1, j: 2, label: "T8+顺品郎" },
    5: { i: 2, j: null, label: "顺品郎单品" },
    6: { i: 3, j: null, label: "小郎酒单品" },
    7: { i: 2, j: 3, label: "顺品郎+小郎酒" },
    8: { i: 1, j: null, label: "T8单品" },
    9: { i: 0, j: null, label: "T6单品" }
  };
  var PRIMARY_IDS = [1, 2, 3, 4];   // 参与排列的 4 个双品组合
  var FALLBACK_IDS = [5, 6, 7, 8, 9]; // 兜底组合顺序

  var STEP = 5;          // 件数递减步长（与原版一致）
  var SEARCH_CAP = 2000; // 主品数量搜索上限（与原版一致）
  var MAX_ITER = 500;    // 单方案最大装箱数（与原版一致）

  /** 生成 [1,2,3,4] 的 24 种排列 */
  function permutations4() {
    var out = [];
    function perm(arr, cur) {
      if (!arr.length) { out.push(cur.slice()); return; }
      for (var k = 0; k < arr.length; k++) {
        var rest = arr.slice(0, k).concat(arr.slice(k + 1));
        perm(rest, cur.concat(arr[k]));
      }
    }
    perm(PRIMARY_IDS.slice(), []);
    return out;
  }

  function validate(products, weightLimit, volumeLimit, minRate) {
    if (!products || products.length < 4) throw new Error("至少需要 4 种货品");
    for (var i = 0; i < products.length; i++) {
      var p = products[i];
      if (!p.name && p.name !== 0) throw new Error("第 " + (i + 1) + " 行货品名称为空");
      if (!(p.weight > 0)) throw new Error("「" + p.name + "」单件重量必须大于 0");
      if (!(p.volume > 0)) throw new Error("「" + p.name + "」单件体积必须大于 0");
      if (!(p.count >= 0)) throw new Error("「" + p.name + "」总件数不能为负");
    }
    if (!(weightLimit > 0)) throw new Error("重量限制必须大于 0");
    if (!(volumeLimit > 0)) throw new Error("体积限制必须大于 0");
    if (!(minRate >= 0 && minRate <= 1)) throw new Error("满载率须在 0~1 之间");
  }

  /** 尝试单品组合，成功返回 sol，否则 null */
  function trySingle(combo, products, avail, W, V, minRate) {
    var i = combo.i;
    var p = products[i];
    if (avail[i] <= 0) return null;
    var maxCount = Math.min(
      avail[i],
      Math.floor(W / p.weight),
      Math.floor(V / p.volume)
    );
    for (var c = maxCount; c > 0; c -= STEP) {
      var w = p.weight * c;
      var v = p.volume * c;
      if (v > V) continue;
      var wr = w / W;
      if (wr >= minRate && wr <= 1.0) {
        return [[i, c], [i, 0], w, v, combo.label];
      }
    }
    return null;
  }

  /** 尝试双品组合，成功返回 sol，否则 null */
  function tryDouble(combo, products, avail, W, V, minRate) {
    var i = combo.i, j = combo.j;
    var pi = products[i], pj = products[j];
    if (avail[i] <= 0 || avail[j] <= 0) return null;
    for (var c1 = Math.min(avail[i], SEARCH_CAP); c1 > 0; c1 -= STEP) {
      var v1 = pi.volume * c1;
      if (v1 > V) continue;
      var remW = W - pi.weight * c1;
      var remV = V - v1;
      if (remW < 0 || remV < 0) continue;
      var maxC2 = Math.min(
        Math.floor(remW / pj.weight),
        Math.floor(remV / pj.volume),
        avail[j]
      );
      for (var c2 = maxC2; c2 > 0; c2 -= STEP) {
        var w = pi.weight * c1 + pj.weight * c2;
        var v = v1 + pj.volume * c2;
        var wr = w / W;
        if (wr >= minRate && wr <= 1.0) {
          return [[i, c1], [j, c2], w, v, combo.label];
        }
      }
    }
    return null;
  }

  function tryCombo(combo, products, avail, W, V, minRate) {
    return combo.j == null
      ? trySingle(combo, products, avail, W, V, minRate)
      : tryDouble(combo, products, avail, W, V, minRate);
  }

  /** 跑单个方案（一个优先级排列），返回方案结果 */
  function runScheme(products, weightLimit, volumeLimit, minRate, priorityList) {
    var avail = products.map(function (p) { return p.count; });
    var results = [];
    var iteration = 0;

    while (iteration < MAX_ITER) {
      iteration++;
      var sol = null;

      // 先按优先级排列尝试主组合 1-4
      for (var k = 0; k < priorityList.length && !sol; k++) {
        sol = tryCombo(COMBOS[priorityList[k]], products, avail, weightLimit, volumeLimit, minRate);
      }
      // 再依次兜底 5-9
      if (!sol) {
        for (var f = 0; f < FALLBACK_IDS.length && !sol; f++) {
          sol = tryCombo(COMBOS[FALLBACK_IDS[f]], products, avail, weightLimit, volumeLimit, minRate);
        }
      }
      if (!sol) break;

      // 扣减可用数量
      [[sol[0][0], sol[0][1]], [sol[1][0], sol[1][1]]].forEach(function (pair) {
        if (pair[1] > 0) avail[pair[0]] -= pair[1];
      });
      results.push(sol);
    }

    return {
      products: products,
      priorityList: priorityList.slice(),
      avail: avail,
      results: results,
      totalRemaining: avail.reduce(function (a, b) { return a + b; }, 0),
      containerCount: results.length,
      totalWeight: results.reduce(function (s, r) { return s + r[2]; }, 0),
      totalVolume: results.reduce(function (s, r) { return s + r[3]; }, 0)
    };
  }

  function comboName(id) { return COMBOS[id].label; }
  function priorityName(list) {
    return list.map(comboName).join(" → ");
  }

  /** 跑全部 24 方案，返回最佳（剩余最少）及所有方案 */
  function optimize(products, weightLimit, volumeLimit, minRate, onProgress) {
    validate(products, weightLimit, volumeLimit, minRate);
    var combos = permutations4();
    var schemes = [];
    var best = null;

    for (var idx = 0; idx < combos.length; idx++) {
      var list = combos[idx];
      var scheme = runScheme(products, weightLimit, volumeLimit, minRate, list);
      scheme.name = priorityName(list);
      schemes.push(scheme);
      if (!best || scheme.totalRemaining < best.totalRemaining) {
        best = scheme;
      }
      if (onProgress) onProgress(idx + 1, combos.length);
    }
    return { best: best, schemes: schemes, combos: combos };
  }

  global.BoxOptimizer = {
    DEFAULT_PRODUCTS: DEFAULT_PRODUCTS,
    COMBOS: COMBOS,
    PRIMARY_IDS: PRIMARY_IDS,
    FALLBACK_IDS: FALLBACK_IDS,
    permutations4: permutations4,
    priorityName: priorityName,
    runScheme: runScheme,
    optimize: optimize,
    validate: validate
  };
})(typeof window !== "undefined" ? window : globalThis);

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.BoxOptimizer;
}

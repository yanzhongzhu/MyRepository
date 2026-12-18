/*!
 * extract.js —— 复合材料录单：从 Word 通知单表格中提取数据的核心逻辑
 * 复刻自原 Python 脚本，改为纯 JS（输入为表格二维数组），便于浏览器与 Node 复用。
 *
 * 原逻辑要点（完整保留）：
 *   - 基本信息取第一个表格，按“标签在左、值在右”查找
 *   - 产品表：自动找表头行（产品名称/规格型号/要求发货量/重量），遇到“进仓编号/唛头”结束
 *   - 重量取值：优先“要求发货量”列，为空再取“重量（Kgs）”列
 */
(function (global) {
  "use strict";

  // 导出的 15 列（与原脚本一致）
  var COLUMNS = [
    "客户名", "通知单号", "交货单号", "订单号", "产品名称", "规格型号",
    "库房", "重量（Kgs）", "包装方式代码", "备注", "送货地点",
    "制单员", "计划发货日期", "要求到货日期", "来源文件"
  ];

  function clean(s) {
    return String(s == null ? "" : s).trim();
  }

  /** 在表格中查找：某行 searchCol 含 searchText，则返回该行 valueCol */
  function findValueInTable(table, searchText, valueCol, searchCol) {
    valueCol = valueCol == null ? 1 : valueCol;
    searchCol = searchCol == null ? 0 : searchCol;
    if (!table) return "";
    for (var i = 0; i < table.length; i++) {
      var row = table[i];
      if (row && row.length > searchCol && String(row[searchCol]).indexOf(searchText) >= 0) {
        var v = row[valueCol] != null ? clean(row[valueCol]) : "";
        if (v) return v;
      }
    }
    return "";
  }

  /**
   * 稳健查找（完善点）：原脚本用固定列号，真实单据里标签列位置会变。
   * 扫描全表所有单元格，找到含标签的单元格后，取同一行它右侧最近的非空单元格为值。
   */
  function findValueSmart(table, searchText) {
    if (!table) return "";
    for (var i = 0; i < table.length; i++) {
      var row = table[i];
      if (!row) continue;
      for (var c = 0; c < row.length; c++) {
        if (String(row[c]).indexOf(searchText) >= 0) {
          for (var r = c + 1; r < row.length; r++) {
            var v = clean(row[r]);
            if (v) return v;
          }
        }
      }
    }
    return "";
  }
  function findInfo(table, text, valueCol, searchCol) {
    return findValueInTable(table, text, valueCol, searchCol) || findValueSmart(table, text);
  }

  /** 从第一个表格提取基本信息 */
  function extractBasicInfo(tables) {
    if (!tables || !tables.length) return {};
    var t = tables[0];
    return {
      "客户名": findInfo(t, "客户名:", 1, 0),
      "通知单号": findInfo(t, "通知单号:", 1, 0),
      "交货单号": findInfo(t, "交货单号:", 1, 0),
      "订单号": findInfo(t, "订单号：", 3, 2) || findInfo(t, "订单号:", 1, 0),
      "备注": findInfo(t, "备注"),
      "送货地点": findInfo(t, "送货地点"),
      "制单员": findInfo(t, "制 单 员"),
      "计划发货日期": findInfo(t, "计划发货日期", 6, 5),
      "要求到货日期": findInfo(t, "要求到货日期", 6, 5)
    };
  }

  /** 从单个产品表格提取产品行 */
  function extractProductsFromTable(table) {
    var products = [];
    if (!table || table.length < 6) return products;

    // 找表头行
    var headerIdx = -1;
    var indicators = ["产品名称", "规格型号", "要求发货量", "重量（Kgs）"];
    for (var i = 0; i < table.length; i++) {
      var row = table[i];
      if (row && row.length >= 7) {
        for (var c = 0; c < row.length; c++) {
          var cell = String(row[c]);
          if (indicators.some(function (ind) { return cell.indexOf(ind) >= 0; })) {
            headerIdx = i;
            break;
          }
        }
        if (headerIdx >= 0) break;
      }
    }
    if (headerIdx === -1) headerIdx = 4; // 兼容旧格式：从第5行起

    // 解析列索引
    var header = table[headerIdx] || [];
    var ci = { product_name: -1, specification: -1, required_qty: -1, warehouse: -1, weight: -1, packaging: -1 };
    header.forEach(function (cellRaw, idx) {
      var cell = String(cellRaw);
      var lower = cell.toLowerCase().replace(/ /g, "").replace(/（/g, "").replace(/）/g, "");
      if (cell.indexOf("产品名称") >= 0) ci.product_name = idx;
      else if (cell.indexOf("规格型号") >= 0) ci.specification = idx;
      else if (cell.indexOf("要求发货量") >= 0) ci.required_qty = idx;
      else if (cell.indexOf("库房") >= 0) ci.warehouse = idx;
      else if (cell.indexOf("重量") >= 0 || lower.indexOf("kgs") >= 0) ci.weight = idx;
      else if (cell.indexOf("包装方式") >= 0) ci.packaging = idx;
    });

    // 找结束行
    var endRow = table.length;
    for (var j = headerIdx + 1; j < table.length; j++) {
      var r = table[j];
      if (!r) continue;
      if (r.some(function (cell) {
        return String(cell).indexOf("进仓编号") >= 0 || String(cell).indexOf("唛头") >= 0;
      })) {
        endRow = j;
        break;
      }
    }

    function cellAt(row, idx) {
      return idx >= 0 && idx < row.length ? clean(row[idx]) : "";
    }

    // 提取产品
    for (var k = headerIdx + 1; k < endRow; k++) {
      var drow = table[k];
      if (!drow) continue;
      var name = cellAt(drow, ci.product_name);
      if (!name || ["产品名称", "规格型号", "库房", "唛头", "总计"].some(function (kw) {
        return name.indexOf(kw) >= 0;
      })) {
        continue;
      }

      // 重量来源判断：优先要求发货量，再重量列
      var weightValue = "";
      var reqQty = cellAt(drow, ci.required_qty);
      if (reqQty && ["0", "0.0", "0.00"].indexOf(reqQty) < 0) {
        weightValue = reqQty;
      }
      if (!weightValue) {
        var wFromCol = cellAt(drow, ci.weight);
        if (wFromCol && ["0", "0.0", "0.00"].indexOf(wFromCol) < 0) {
          weightValue = wFromCol;
        }
      }

      products.push({
        "产品名称": name,
        "规格型号": cellAt(drow, ci.specification),
        "库房": cellAt(drow, ci.warehouse),
        "重量（Kgs）": weightValue,
        "包装方式代码": cellAt(drow, ci.packaging),
        "重量来源": reqQty ? "要求发货量" : "重量列"
      });
    }
    return products;
  }

  /** 处理一份文件：tables = [[...],[...]]，返回记录数组 */
  function extractDocument(tables, sourceFile) {
    var basic = extractBasicInfo(tables);
    var allProducts = [];
    (tables || []).forEach(function (t) {
      allProducts = allProducts.concat(extractProductsFromTable(t));
    });
    return allProducts.map(function (p) {
      var rec = {};
      Object.keys(basic).forEach(function (k) { rec[k] = basic[k]; });
      Object.keys(p).forEach(function (k) { rec[k] = p[k]; });
      rec["来源文件"] = sourceFile || "";
      return rec;
    });
  }

  global.CompositeExtract = {
    COLUMNS: COLUMNS,
    findValueInTable: findValueInTable,
    extractBasicInfo: extractBasicInfo,
    extractProductDataFromTable: extractProductsFromTable,
    extractDocument: extractDocument
  };
})(typeof window !== "undefined" ? window : globalThis);

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.CompositeExtract;
}

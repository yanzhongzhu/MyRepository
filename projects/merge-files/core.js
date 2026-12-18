/*!
 * core.js —— 表格合并核心逻辑（纯计算，不依赖 DOM）
 * 依赖全局 XLSX（SheetJS）。在浏览器中由 index.html 加载；
 * 在 Node 中可通过设置 global.XLSX 后 require 本文件做测试。
 */
(function (global) {
  "use strict";

  var XLSX = global.XLSX;

  var CSV_EXTS = ["csv", "tsv", "txt"];

  function extOf(name) {
    var m = /\.([^.]+)$/.exec(name || "");
    return m ? m[1].toLowerCase() : "";
  }

  /** 按编码把 ArrayBuffer 解成字符串（浏览器 / Node22 均有 TextDecoder） */
  function decodeBytes(ab, encoding) {
    var bytes = new Uint8Array(ab);
    var enc = encoding || "auto";
    // 去 UTF-8 BOM
    function stripBom(b) {
      return b.length >= 3 && b[0] === 0xef && b[1] === 0xbb && b[2] === 0xbf
        ? b.subarray(3)
        : b;
    }
    if (enc === "auto") {
      var body = stripBom(bytes);
      try {
        return new TextDecoder("utf-8", { fatal: true }).decode(body);
      } catch (e) {
        return new TextDecoder("gb18030").decode(bytes);
      }
    }
    if (enc === "utf8") {
      return new TextDecoder("utf-8").decode(stripBom(bytes));
    }
    // gbk / gb18030
    return new TextDecoder("gb18030").decode(bytes);
  }

  /** 解析一个 ArrayBuffer 为若干工作表：{ sheets:[{name, aoa}], kind } */
  function parseWorkbook(ab, opts) {
    opts = opts || {};
    var ext = extOf(opts.name || "");
    var isCsv = CSV_EXTS.indexOf(ext) >= 0;
    var wb;

    if (isCsv) {
      var text = decodeBytes(ab, opts.encoding);
      var readOpts = { type: "string", cellDates: true };
      if (ext === "tsv") readOpts.FS = "\t";
      wb = XLSX.read(text, readOpts);
    } else {
      wb = XLSX.read(ab, { type: "array", cellDates: true });
    }

    var sheets = wb.SheetNames.map(function (nm) {
      return {
        name: nm,
        aoa: XLSX.utils.sheet_to_json(wb.Sheets[nm], {
          header: 1,
          defval: "",
          blankrows: false,
          raw: true
        })
      };
    });
    return { sheets: sheets, kind: isCsv ? "csv" : "excel" };
  }

  function isEmptyRow(row) {
    if (!row) return true;
    for (var i = 0; i < row.length; i++) {
      if (row[i] != null && String(row[i]).trim() !== "") return false;
    }
    return true;
  }

  function buildNameMap(header) {
    var m = Object.create(null);
    (header || []).forEach(function (h, i) {
      var k = String(h == null ? "" : h).trim();
      if (k && m[k] === undefined) m[k] = i;
    });
    return m;
  }

  function maxWidth(aoa) {
    var w = 0;
    aoa.forEach(function (r) {
      if (r && r.length > w) w = r.length;
    });
    return w;
  }

  function normalizeRow(row, len) {
    var out = new Array(len);
    for (var i = 0; i < len; i++) {
      out[i] = row && row[i] != null ? row[i] : "";
    }
    return out;
  }

  function remapRow(row, thisMap, baseHeader) {
    var out = new Array(baseHeader.length);
    for (var i = 0; i < baseHeader.length; i++) {
      var key = String(baseHeader[i] == null ? "" : baseHeader[i]).trim();
      var src = thisMap[key];
      out[i] = src !== undefined && row[src] != null ? row[src] : "";
    }
    return out;
  }

  /**
   * 合并多个数据块（每个块来自一个工作表）。
   * blocks: [{ aoa: [[...], ...], label: "文件名/工作表" }]，按用户给定顺序。
   * opts:
   *   hasHeader     首行是否为表头（默认 true）
   *   align         'name' 按表头名称对齐 | 'pos' 按列位置对齐（默认 'name'）
   *   skipSubHeader 是否跳过后续文件的表头行（默认 true）
   * 返回 { aoa, stats }
   */
  function mergeBlocks(blocks, opts) {
    opts = opts || {};
    var hasHeader = opts.hasHeader !== false;
    var align = opts.align === "pos" ? "pos" : "name";
    var skipSubHeader = opts.skipSubHeader !== false;

    // 过滤空块；清洗每块的空行
    var clean = [];
    blocks.forEach(function (b) {
      var aoa = (b && b.aoa ? b.aoa : []).filter(function (r) {
        return !isEmptyRow(r);
      });
      if (aoa.length) {
        clean.push({ aoa: aoa, label: b.label || "" });
      }
    });

    if (!clean.length) {
      return {
        aoa: [],
        stats: { files: 0, rows: 0, cols: 0, skipped: 0, emptyBlocks: blocks.length }
      };
    }

    // 基准表头取自第一个非空块
    var first = clean[0].aoa;
    var header = hasHeader ? first[0].slice() : null;
    var nameMap = header && align === "name" ? buildNameMap(header) : null;
    var colCount = header
      ? header.length
      : Math.max.apply(
          null,
          clean.map(function (b) {
            return maxWidth(b.aoa);
          })
        );
    if (colCount < 1) colCount = 1;

    var data = [];
    var skipped = 0;

    clean.forEach(function (b, bi) {
      var aoa = b.aoa;
      var rows;
      if (hasHeader) {
        var thisHeader = aoa[0];
        if (bi === 0) {
          rows = aoa.slice(1);
        } else if (align === "name") {
          var thisMap = buildNameMap(thisHeader);
          rows = aoa.slice(1).map(function (r) {
            return remapRow(r, thisMap, header);
          });
          skipped++;
        } else {
          rows = skipSubHeader ? aoa.slice(1) : aoa;
          if (skipSubHeader) skipped++;
        }
      } else {
        rows = aoa;
      }
      rows.forEach(function (r) {
        data.push(normalizeRow(r, colCount));
      });
    });

    var finalAoa = hasHeader ? [header].concat(data) : data;
    return {
      aoa: finalAoa,
      stats: {
        files: clean.length,
        rows: data.length,
        cols: colCount,
        skipped: skipped,
        emptyBlocks: blocks.length - clean.length,
        header: header || null
      }
    };
  }

  /** 生成工作簿（供预览 / 导出共用） */
  function buildWorkbook(aoa, sheetName) {
    var ws = XLSX.utils.aoa_to_sheet(aoa);
    var colCount = aoa.length ? maxWidth(aoa) : 0;
    var widths = [];
    for (var c = 0; c < colCount; c++) {
      var max = 8;
      for (var r = 0; r < Math.min(aoa.length, 120); r++) {
        var v = aoa[r] && aoa[r][c];
        if (v != null) {
          var len = String(v).length;
          if (len > max) max = len;
        }
      }
      widths.push({ wch: Math.min(max + 2, 42) });
    }
    ws["!cols"] = widths;
    var wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, sheetName || "合并结果");
    return wb;
  }

  global.TableMergeCore = {
    parseWorkbook: parseWorkbook,
    decodeBytes: decodeBytes,
    mergeBlocks: mergeBlocks,
    buildWorkbook: buildWorkbook,
    extOf: extOf
  };
})(typeof window !== "undefined" ? window : globalThis);

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.TableMergeCore;
}

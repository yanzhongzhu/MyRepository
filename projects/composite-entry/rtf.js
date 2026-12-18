/*!
 * rtf.js —— RTF 文本解析：从 RTF 中提取表格行（二维数组）
 * 针对本场景（iText 导出的 RTF 通知单，扩展名却是 .doc）优化：
 *   - 中文以标准 \uN Unicode 转义编码，可无损还原
 *   - 表格行以 \trowd 开始、\cell 分隔单元格、\row 结束
 * RTF 无 docx 那样的“多表”边界，整份文档的表格行归入一张表返回：[ [cell,...], ... ]
 * 纯字符串处理，浏览器与 Node 通用。
 */
(function (global) {
  "use strict";

  /** RTF 片段 → 纯文本（还原 \uN 中文、跳过控制字） */
  function decodeFragment(s) {
    var out = [];
    var i = 0, n = s.length;
    while (i < n) {
      var c = s.charAt(i);
      if (c === "\\") {
        var nx = s.charAt(i + 1);
        if (nx === "u") {
          var m = /^\\u(-?\d+)/.exec(s.slice(i));
          if (m) {
            var code = parseInt(m[1], 10);
            if (code < 0) code += 65536;
            out.push(String.fromCharCode(code));
            i += m[0].length;
            if (i < n && s.charAt(i) === "?") i++;
            continue;
          }
        }
        if (nx === "'") {
          var hx = s.slice(i + 2, i + 4);
          if (/^[0-9a-fA-F]{2}$/.test(hx)) {
            out.push(String.fromCharCode(parseInt(hx, 16)));
            i += 4;
            continue;
          }
        }
        var cm = /^\\[a-zA-Z]+-?\d* ?/.exec(s.slice(i)) || /^\\./.exec(s.slice(i));
        if (cm) { i += cm[0].length; continue; }
        i++;
        continue;
      }
      if (c === "{" || c === "}" || c === "\r" || c === "\n" || c === "\t") { i++; continue; }
      out.push(c);
      i++;
    }
    return out.join("");
  }

  /** 完整 RTF 文本 → [表格]（表格 = 行数组） */
  function rtfToTables(doc) {
    var rows = [];
    var currentRow = null;
    var currentCell = [];

    function flushCell() {
      if (!currentRow) return;
      currentRow.push(decodeFragment(currentCell.join("")).trim());
      currentCell = [];
    }
    function flushRow() {
      if (!currentRow) return;
      flushCell();
      rows.push(currentRow);
      currentRow = null;
    }

    var i = 0, n = doc.length;
    while (i < n) {
      var c = doc.charAt(i);
      if (c === "\\") {
        var rest = doc.slice(i);
        if (/^\\trowd\b/.test(rest)) {          // 新表格行
          flushRow();
          currentRow = []; currentCell = [];
          i += 6; continue;
        }
        var cellm = /^\\cell\b/.exec(rest);     // 单元格结束（不匹配 \cellx）
        if (cellm) { flushCell(); i += cellm[0].length; continue; }
        var rowm = /^\\row\b/.exec(rest);       // 行结束
        if (rowm) { flushRow(); i += rowm[0].length; continue; }
        var um = /^\\u(-?\d+)\??/.exec(rest);   // \uN 中文
        if (um) {
          var code = parseInt(um[1], 10);
          if (code < 0) code += 65536;
          currentCell.push(String.fromCharCode(code));
          i += um[0].length; continue;
        }
        if (/^\\'[0-9a-fA-F]{2}/.test(rest)) {  // \'XX
          currentCell.push(String.fromCharCode(parseInt(rest.slice(2, 4), 16)));
          i += 4; continue;
        }
        var cm = /^\\[a-zA-Z]+-?\d* ?/.exec(rest) || /^\\./.exec(rest);
        if (cm) { i += cm[0].length; continue; }
        i++; continue;
      }
      if (c === "{" || c === "}" || c === "\r" || c === "\n" || c === "\t") { i++; continue; }
      if (currentRow) currentCell.push(c);
      i++;
    }
    flushRow();

    // 过滤全空行
    var clean = rows.filter(function (row) {
      return row.some(function (cell) { return cell && cell.trim(); });
    });
    return clean.length ? [clean] : [];
  }

  global.RTF = { rtfToTables: rtfToTables, decodeFragment: decodeFragment };
})(typeof window !== "undefined" ? window : globalThis);

if (typeof module !== "undefined" && module.exports) {
  module.exports = globalThis.RTF;
}

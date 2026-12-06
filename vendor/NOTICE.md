# Vendor 第三方预构建资源登记（r16）

本项目前端在**本地内置**以下第三方预构建库（不走 CDN、不参与构建、不引入运行时 npm）。
仅复制运行所需文件；**不含** `package.json` / `node_modules` / `dist/` / 任何 `*.min.js`。

## PDF.js
- 包名/版本：`pdfjs-dist@6.5.438`
- 来源：https://www.npmjs.com/package/pdfjs-dist
- 许可证：Apache-2.0
- 复制文件：
  - `vendor/pdfjs/pdf.min.mjs`
  - `vendor/pdfjs/pdf.worker.min.mjs`
  - `vendor/pdfjs/cmaps/*.bcmap`
  - `vendor/pdfjs/standard_fonts/*`
  - `vendor/pdfjs/wasm/*`（JPX/JBIG2/QCMS 解码，含许可证文本与降级脚本）
- 打包日期：2026-12-06

## KaTeX
- 包名/版本：`katex@0.19.1`
- 来源：https://www.npmjs.com/package/katex
- 许可证：MIT
- 复制文件：
  - `vendor/katex/katex.mjs`
  - `vendor/katex/katex.css`
  - `vendor/katex/fonts/*`
- 打包日期：2026-12-06

## 维护说明
- 升级时替换上述文件并更新本文件版本号与打包日期。
- 不得把 `dist/` 目录整体拷入（零依赖机检禁止 `dist` 目录名）；`pdf.min.mjs` / `pdf.worker.min.mjs` 为 `.mjs`，不违反 `.min.js` 禁令。
# Inter Mono

Inter Mono 是一款基于 [Inter](https://github.com/rsms/inter) 的等宽字体，适用于代码编辑器和终端。提供 Regular、Italic、Bold 和 Bold Italic 四种样式。

> 本仓库完全由 GPT 生成。

## 试排与安装

在 [GitHub Releases](https://github.com/AgentXK/InterMono/releases/latest) 下载字体。想先试排，可以将仓库下载到本地，在浏览器中打开 [dist/specimen.html](dist/specimen.html)，输入自己的代码，调整字号，切换粗体和斜体。

- **桌面**　安装 [TTF](dist/ttf/) 目录下的四个文件，在编辑器或终端中选择 `Inter Mono`。需要 CFF 轮廓时可选用 [OTF](dist/otf/)。两种格式的字体名称相同，安装其中一套即可。
- **网页**　将 [inter-mono.css](dist/inter-mono.css) 和 [woff2/](dist/woff2/) 放在同一目录下。引入样式表后，设置 `font-family: 'Inter Mono', monospace;`。

终端建议使用默认行距。额外的行间留白可能使框线断开。网页中的终端区域可设置 `line-height: 1.296875;`。

在技术文档中，连续段落可以从 1.5 倍行高开始试排。中英文混排时，汉字由中文字体显示。表格对齐请使用独立的列，避免用空格估算汉字宽度。

## 字体特点

- `0` 带中心点，`1` 带底座，`I` 上下都有横画，方便区分 `0O` 和 `1Il`。
- 每个字符只提供默认字形。`!=`、`->`、`===` 等代码组合逐字符显示。
- 正文中的弯引号 `“ ” ‘ ’`、代码里的直引号 `' "` 和尺寸标记 `′ ″` 各有不同的形状。连字符 `‐`、短破折号 `–` 和长破折号 `—` 依次加长。
- 字母和十进制数字加入了小字号微调（Hinting）。框线、盲文和 Powerline 保留原有的字格对齐方式。
- 覆盖 1,433 个 Unicode 码位，包含拉丁、希腊和西里尔字母，以及箭头、数学符号、上下标和分数。
- 支持全部 160 个框线与方块字符、256 个盲文点阵字符和 7 个基础 Powerline 字符。
- 可直接显示终端提示符 `❯ ❮`、Git 状态箭头 `⇣ ⇡ ⇠ ⇢`、执行结果 `✔ ✘` 和复选框 `☐ ☑ ☒`。

## 从源码构建

[源字体](vendor/) 随项目提供，无需另行安装。在项目根目录激活 Python 虚拟环境后运行以下命令。

```bash
python -m pip install -r requirements.txt
python src/build.py
```

构建结果保存在 [dist/](dist/)。脚本按[字符表](src/repertoire.py)核对四种样式和三种格式的码位，检查等宽步进、行高和框线连接。每个字格宽 1232 单位、高 2656 单位，每 em 为 2048 单位。组合附标不占用额外字格。

构建时使用 ttfautohint 为 TTF 和 WOFF2 生成相同的 TrueType 指令，使用 AFDKO 为 OTF 生成 CFF 提示。脚本用 FreeType 逐字检查 8–32 ppem 下的指令和字宽，在 10–32 ppem 下检查 `i j ! ? ¡ ¿` 的点与主体之间的间隙、可见 ASCII 字符及常用标点和符号连排时的笔画接触、实心方块的边缘覆盖和 `░▒▓` 的填充率。

如果环境中有 `hb-shape`，构建脚本会用 HarfBuzz 检查字母、数字、数学符号和虚线圆与附标形成的 6,760 种单附标组合，并测试预组字、分解序列、叠加重音和等价空格。在装有 Swift 工具链的 macOS 上，脚本还会用 Core Text 检查桌面字体的字宽、轮廓边界和字体回退。

## 许可

Inter Mono 采用 [SIL Open Font License](LICENSE.txt)。

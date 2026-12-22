# Inter Mono

Inter Mono 是一款基于 [Inter](https://github.com/rsms/inter) 的等宽字体，适用于代码编辑器和终端。提供 Regular、Italic、Bold 和 Bold Italic 四种样式。

## 试排与安装

打开[网页试排](specimen.html)，可以输入自己的代码，调整字号，切换粗体和斜体。

- **桌面**　安装 [TTF](ttf/) 目录下的四个文件，在编辑器或终端中选择 `Inter Mono`。需要 CFF 轮廓时可选用 [OTF](otf/)。两种格式的字体名称相同，安装其中一套即可。
- **网页**　将 [inter-mono.css](inter-mono.css) 和 [woff2/](woff2/) 放在同一目录下。引入样式表后，设置 `font-family: 'Inter Mono', monospace;`。

终端建议使用默认行距。额外的行间留白可能使框线断开。网页中的终端区域可设置 `line-height: 1.296875;`。

## 字体特点

- `0` 带中心点，`1` 带底座，`I` 上下都有横画，方便区分 `0O` 和 `1Il`。
- 每个字符只提供默认字形。`!=`、`->`、`===` 等代码组合逐字符显示。
- 字母和十进制数字加入了小字号微调（Hinting）。框线、盲文和 Powerline 保留原有的字格对齐方式。
- 覆盖 1,433 个 Unicode 码位，包含拉丁、希腊和西里尔字母，以及箭头、数学符号、上下标和分数。
- 支持全部 160 个框线与方块字符、256 个盲文点阵字符和 7 个基础 Powerline 字符。
- 可直接显示终端提示符 `❯ ❮`、Git 状态箭头 `⇣ ⇡ ⇠ ⇢`、执行结果 `✔ ✘` 和复选框 `☐ ☑ ☒`。

## 许可

Inter Mono 采用 [SIL Open Font License](LICENSE.txt)。

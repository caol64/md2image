# 字体

字体随源码一起提交在本目录，也在 `src/md2image/assets/fonts/` 有一份用于打包进 wheel。
两处内容相同；`src/` 那份是安装后实际被加载的副本，改字体时两处都要更新。

| 文件 | 用于哪些字符 | 授权 |
|---|---|---|
| `ZCOOLKuaiLe-Regular.ttf` | 汉字、假名、全角标点（`，。、；：！？（）《》「」`） | SIL OFL 1.1 |
| `JetBrainsMono-Bold.ttf` | 拉丁字母、数字、半角符号（正文与表头） | SIL OFL 1.1 |
| `JetBrainsMono-Regular.ttf` | 仅行内代码 `` `code` `` | SIL OFL 1.1 |

三款字体都允许商用与随项目分发；OFL 要求保留版权声明，改动后分发需换名。

西文用 Bold 是因为 ZCOOL 的笔画偏重，Regular 的等宽字放在旁边显得发虚；行内代码仍用 Regular——它靠字形与正文区分，再加粗会过重。

换字体：命令行 `--font` / `--latin-font` / `--code-font`，或主题 YAML 里 `typography.{heading,body,latin,code}.font`。
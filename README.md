# 同方泰德水印替换工具（仅logo部分）v2.0

跟主程序 `watermark_replacer.py` 处理的是同一类水印卡片，但这个版本
是**单独的、独立的脚本**，只做一件事：替换原图里【logo+标题】这一块
蓝色条（顶部 header），其余内容——中间的灰色信息行、图片其他任何部
分（包括如果原图本来就带着底部"维保单位"条）——全部原样保留，不裁
剪、不新增、不缩放画布。

如果你需要把底部"维保单位"条也一起换掉，请用主程序
`watermark_replacer.py`（适用于 header+bar 都存在的图）。这个脚本只
负责换 header，不管原图底部有没有 bar、bar 内容是什么，都不会去碰它。

## 文件说明

```
watermark_logo_only.py       # 主程序
header_tongfangtaider.jpg    # 顶部素材图（仅用于裁出左侧 logo）
config.txt                   # 默认标题配置（首次运行会自动生成）
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 最简单的用法（推荐，适合日常批量处理）

1. 双击运行一次 `watermark_logo_only.exe`（或不带参数运行脚本），
   程序会在同目录下生成一个 `config.txt` 模板。
2. 用记事本打开 `config.txt`，把 `site=` 改成这批照片的标题，保存。
3. 以后只要把图片（或整个文件夹里的图片）**直接拖到 exe 图标上**，
   就会自动用 `config.txt` 里的内容处理，输出到同目录的 `output` 文件夹。

`config.txt` 示例：

```
site=中国农业银行北方数据中心
```

## 命令行用法（适合一次性处理 / 跑不同标题）

```bash
# 单张，命令行参数会覆盖 config.txt 里的对应项
python watermark_logo_only.py photo.jpg --site "中国农业银行北方数据中心"

# 批量
python watermark_logo_only.py *.jpg --site "..." -o ./my_output

# 手动指定中文字体（自动查找失败时使用）
python watermark_logo_only.py photo.jpg --site "..." --font "C:\Windows\Fonts\msyh.ttc"
```

## 跟主程序的关键区别

1. **检测**：只需要找到顶部 logo+标题 蓝色条的位置（不要求像主程序
   那样必须同时检测到顶部和底部两条蓝色区域）。卡片整体高度判定、
   列方向左右边界、蓝色通道差异判蓝色这些核心检测逻辑，跟主程序
   v3.10 验证过的方案完全一致。如果原图后面还有别的蓝色区域（比如
   本来就有完整的底部维保单位条），这里只取第一段（也就是 header），
   不会去处理或影响后面的内容。

2. **只替换 header**：检测到 header 的位置后，直接拿新渲染的
   logo+标题图覆盖原图里这一块区域，输出图片的尺寸跟原图完全一致，
   不裁剪、不新增画布、不留白。

## 中文字体

跟主程序一致，会按顺序自动查找系统里的中文字体，找不到时报错提示用
`--font` 手动指定，详见主程序 README。

## EXE 生成

跟主程序使用同样的 GitHub Actions 自动打包流程：上传所有文件后，点击
仓库 **Actions** 标签，等待自动打包完成，在 Artifacts 中下载
`watermark_logo_only_exe.zip`。打包出的 exe 是单文件，内置了
`header_tongfangtaider.jpg`，不需要额外携带这张图。

打包出的 exe 用法和上面一致：双击运行一次生成/编辑 `config.txt`，
之后把图片拖到 exe 图标上即可；也可以在命令行用 `--site` 覆盖。

## 更新说明

### v2.0：去掉底部维保单位条相关功能，只保留 header 替换

v1.x 曾经尝试在底部新增一条"维保单位"信息条，但围绕这条新增内容该
贴在哪、要不要裁剪原图、会不会留白/悬浮，来回调整了几轮（v1.0 → 
v1.1 → v1.2）还是不够顺手。v2.0 直接把这部分去掉，只做"换 header"
这一件事，原图其余内容保持原样——范围更小，但更简单、更不容易出错，
也不再需要区分"原图有没有底部 bar"这两种场景（不管有没有，反正都
不碰）。

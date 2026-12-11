# iconstyle-drift

图标集最怕的不是画得丑，是第二版就不是一套了。线宽悄悄从 1.5 变 3，调色板里混进一个正红，
圆角从 2 跳到 6 —— 单张都说得过去，放一起就露馅。

这块做两件事：先从现有图标集量出一份**风格契约**（`style.json`），再拿它判新图漂没漂。
契约里的每条边界都来自你给的样本，不是谁定的规范值。

## 做什么

```bash
python iconstyle.py sample icons/ -o style.json          # 量现有这套
python iconstyle.py check  style.json new-icon.svg       # 判新图
python iconstyle.py check  style.json icons/ -o report   # 批量
```

规则十二条，每条带固定码，报元素下标和实际值：

| 码 | 判什么 | 扣分 |
|---|---|---|
| `S001` | viewBox 尺寸出了样本范围 | 25 |
| `S011` | 整张图没有 viewBox | 20 |
| `S003` | 颜色不在样本调色板 | 15 |
| `S004` | 实心/描边策略和样本不一致 | 15 |
| `S002` | stroke-width 不在样本集合 | 12 |
| `S005` / `S006` | 线帽线接 / 圆角越界 | 8 |
| `S007` / `S009` | path 命令集越界 / 图层数偏离 | 6 |
| `S008` / `S010` | 坐标精度超过样本 / 用了样本没有的 transform | 4-5 |
| `S012` | 文件根本不是能解析的 SVG | 40 |

分数 100 减扣分，地板 0。低于 `--threshold`（默认 80）判 `drift`，退出码 1；全过退出码 0；
参数或契约读不了退出码 2。

几个刻意的取舍：

- **继承要跟**。真实图标集把 `stroke`、`stroke-linecap` 写在根 `<svg>` 上往下继承，只读图形元素会
  把调色板和线宽抽空。采样和判定都按「元素没写就取根上的值」处理。
- **契约是相对的**。换一套 16px、2px 描边、直角收尾的图标，重新 `sample` 一遍，边界整组跟着换，
  没有硬编码的 24px 前提。
- **样本少于 2 个直接拒**。单张图标定不出范围，只有一份 `min == max`，判什么都是过或什么都拦。
- **只报不修**。判定是给人和 CI 看的，不动你的文件。

`--json` 输出 `{"threshold": .., "results": [{"target", "score", "verdict", "findings": [...]}]}`，
字段名固定，接 CI 只要看退出码。

## 怎么跑

只要 Python 3.8+，零依赖，标准库 `xml.etree` 解析。

```bash
python -m unittest discover -s . -t .        # 35 例
python iconstyle.py sample fixtures/corpus -o /tmp/style.json
python iconstyle.py check /tmp/style.json fixtures/new-clean.svg   # score=100 exit 0
python iconstyle.py check /tmp/style.json fixtures/drift/viewbox32.svg  # S001 exit 1
```

`fixtures/corpus/` 是五张大图标（24px、1.5 描边、圆帽圆接、单色 `#111827`、只描不填）。
`fixtures/drift/` 是按码一一对应的十二个坏样本，`fixtures/new-clean.svg` 是同风格的新形状，
用来证明规则不会见谁拦谁。

推荐接法：画图前先 `sample` 一次落盘进仓库，出图后跑 `check`，把 `--threshold` 定在团队的容忍度上。
样例库改了（真要换风格）就重采样，diff 一下 `style.json` 看清放宽了哪几条。

## 上游

`Jaksenc/icon-design`（MIT）—— 借鉴它「先采样既有图标资产，用现存风格约束新图，而不是一句话让模型自由发挥」
的流程骨架：先看后画，样本是约束源。代码一行没搬，按它的思路重写了取 token 和判定两段。

它停在提示词层，「匹配得像不像」由人眼看；这块把匹配换成可执行的数值边界和固定码。

详见 `upstream.md`。

## 许可

本目录原创部分 MIT，见 `LICENSE`。没有搬运上游代码，因此不附带上游 LICENSE 文件。

## 原创

上游只把「先匹配现有风格」写进提示词，靠人眼收工；这里把它变成从样本集量出的边界 + 十二条
带扣分的 drift 判定 + 稳定退出码，同一份契约可回归、可进 CI，换风格时重采样即可。

# RepoMeter · 给 Git 提交设置体积预算

[English](README.md) · [JSON 字段](docs/report.md) · [MIT 许可证](LICENSE)

**在提交前发现大文件，不必扫描整个工作目录。** 默认统计 Git 暂存区，
也可以指定任意两个本地版本。未暂存修改、未跟踪文件和本地构建缓存不会影响暂存区测量。

例如，删除一个 100 MiB 压缩包，同时加入一段 80 MiB 视频，仓库净减少 20 MiB。
只限制总增长会通过，但限制单路径增量就能单独拦住视频。

~~~sh
repometer --against HEAD --max-growth 0 --max-file-growth 5MiB
~~~

## 运行

需要 Python 3.10+ 和可从 PATH 启动的 Git。运行期不依赖第三方 Python 库。
在源码目录里任选一种方式：

~~~powershell
# 安装命令，建议使用虚拟环境
python -m pip install .
repometer D:\你的仓库 --max-total 200MiB --max-file 5MiB

# 或用标准库打包为可移动的单文件，无需安装
python tools/build_zipapp.py
python dist/repometer.pyz D:\你的仓库 --top 5
~~~

拿到现成的 `repometer.pyz` 后可直接运行 `python repometer.pyz D:\你的仓库`。
指定的路径只用于定位仓库，即使从子目录启动，也会统计整个仓库。

## 实用命令

~~~sh
# 暂存区与最近一次提交比较
repometer --against HEAD --max-growth 2MiB --max-file-growth 1MiB

# 比较两个版本，不受当前暂存区影响
repometer --source HEAD --against HEAD~1 --format markdown

# 两边同时忽略第三方目录与 source map，输出 JSON
repometer --exclude 'vendor/*' --exclude '*.map' --format json > sizes.json

# 只看预算结论，不显示榜单
repometer --max-files 10000 --top 0

# 从可纳入版本管理的 JSON 读取团队预算；命令行参数可逐项覆盖
repometer . --budget-file .repometer.json --against HEAD
~~~

`.repometer.json` 示例：

~~~json
{
  "max_total": "200MiB",
  "max_file": "20MiB",
  "max_files": 10000,
  "max_growth": "10MiB",
  "max_file_growth": "4MiB"
}
~~~

配置必须是 UTF-8 JSON 对象；字节预算可写非负整数（字节）或带单位字符串，
`max_files` 必须是非负整数。未知字段、重复字段和非法值会以错误退出，不会静默忽略。
显式传入的 `--max-*` 参数优先覆盖同名配置；未指定的预算继续使用文件中的值。

首次提交前没有 HEAD，省略 `--against HEAD`。CI 中需要先准备好两个版本及其对象。
如果限制用于合并门禁，应使用可信版本的工具和预算配置。

| 参数 | 含义 |
| --- | --- |
| `--max-total` | 所有普通文件的逻辑字节数之和 |
| `--max-file` | 最大单文件字节数 |
| `--max-files` | 普通文件数量，含空文件 |
| `--max-growth` | 与基线相比的净增量，需指定 `--against` |
| `--max-file-growth` | 任一路径的最大正增量，需指定 `--against` |
| `--budget-file JSON` | 从可版本管理的 JSON 加载预算；显式 `--max-*` 参数优先 |

恰好等于限制也算通过。默认单位为字节，仅支持整数。1 KB = 1,000 B，
1 KiB = 1,024 B，另支持 MB、MiB、GB、GiB、TB、TiB。退出码：
**0** 通过、**1** 超预算、**2** 参数或测量错误。超预算仍输出完整报告。

## 统计边界

- 统计非压缩 Git blob 的逻辑字节，不是磁盘占用、历史体积、网络传输量或 LFS 实体。
  同一内容出现在两条路径时按两份计费。重命名视为删除旧路径、添加新路径。
- 符号链接和子模块只计数不跟随。意向添加的文件可能作为空路径计数。
  暂存区有未解决的冲突时会报错，不会悄悄漏算。
- `--exclude` 可重复，区分大小写，以斜杠分隔的相对仓库根目录路径匹配。
  星号可以跨目录。`--top` 默认 10，只影响榜单，不影响检查范围。
- 工具通过参数数组启动 Git，查询清单和对象长度。请使用可信的 Git、配置和仓库，
  并确保所需对象已下载。报告包含文件名，公开前请复核隐私信息。

安装后运行 `python -m unittest discover -s tests -v` 执行测试。

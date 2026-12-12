# Su-47 自建工程 · 工具怎么选

[项目说明](../README.md) · [节点教学](../../../docs/guides/blender-aircraft-animation/README.md) · [模型排错](../../../docs/troubleshooting/models.md)

**先选要回答的问题。** 如果你只想让襟翼动起来，先看节点教学。这里是作者当年检查工程用的小工具。部分脚本一启动就会读取本机样本或写入工作目录，先看文件开头的路径和依赖。

| 目的 | 文件入口 |
| --- | --- |
| 准备环境或查样本 | [工具准备](setup_tooling.ps1) · [CDK 来源](find_cdk_urls.py) · [本地样本](extract_stock_unit.py) |
| 检查 DAG 节点 | [解析器](inspection/parse_dag_and_grp.py) · [转轴](inspection/inspect_control_axes.py) · [轮子](inspection/check_i185_wheels.py)。后两个脚本从同一目录导入解析器。 |
| 查看导出结果 | [碰撞与 DAG](inspection/inspect_collision_and_dag.py) · [材质与动画](inspection/inspect_i185_materials_and_anim.py) · [GRP 样本](inspection/inspect_su27_fm_and_grp.py) |
| 读旧实验日志 | [Stage B 扫描脚本](scan_stageb_logs.py) |
| 找回早期工作 | 先读 [恢复清单](../recovered-dsh/RECOVERY_MANIFEST.md)。只有追溯旧会话时才进入 [recovery/](recovery/)，不需要跑恢复脚本才能构建模型。 |

旧记录里的 `tools/<脚本名>` 现在按用途归入 [inspection/](inspection/) 或 [recovery/](recovery/)。目录中的代码对应历史工具链，旧会话和客户端数据需自行持有。不要把个人会话原件放进仓库。

© TinMinL · [原仓](https://github.com/TinMinL/wop-mods) · [许可](../../../LICENSE)

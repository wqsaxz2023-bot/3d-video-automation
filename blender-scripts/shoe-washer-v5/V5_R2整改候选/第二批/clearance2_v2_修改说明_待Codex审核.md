# clearance2_v2 修改说明（待 Codex 审核）

日期：2026-10-29。依据：`$HOME/Documents/Codex/2026-10-28/3d-commercial-studio/outputs/洗鞋机_clearance2_只读复核_2026-10-29.md`。

## 本轮状态

- 新文件：`第二批/scripts/clearance2_v2.py`（936 行，SHA256 `8db3dabd1b486cc48ee227e94b4cae2d394860d44a042a2494088d70e4a52eea`）。
- 原文件保留未改：`第二批/scripts/clearance2.py`（113 行，SHA256 `6ac6469d835c9e964273081b1062fb6623e51855ef9ac8dac153ffa2832e3e5a`），以及第二批其余 15 个已有文件。
- **本轮只做了 `ast.parse` 静态语法解析（通过）**。新旧脚本都没有导入或执行；没有读模型、没有做合成构型测试、没有测性能；也没有安装或升级依赖。因此脚本里每个 trimesh/FCL API 调用、包含判定和窗口裁剪都还是**未验证的源码**，不能当作 R2 几何问题已解决。
- 核对情况：`data/clearance2_results.json` 仍不存在；本次 `ps` 没有看到 clearance2/path2 进程。旧后台任务 b2j5s7x42 为什么没有结果，目前仍不知道。

## 运行模式（默认不扫描）

| 模式 | 做什么 | 不做什么 |
|---|---|---|
| `env` | 记录解释器路径/版本、包的元数据版本、两个 GLB 和本脚本的 SHA256、参数 hash | 不导入几何库，不读模型 |
| `check`（默认） | 在 env 基础上实际导入依赖并记录版本与路径；读两个模型；做组件筛选、身份、单位和闭合性自检；写 `selection_manifest.json`、`selection_lock_candidate.json`、`plan.json`（计划位姿数） | 不扫描。注意：仍要读完整几何并 split 组件，耗时和内存都没测过，不保证“几秒” |
| `selftest` | 合成构型回归：独立、完全包含、跨面相交、贴面、开口外层，以及窗口裁剪（端点在窗口外）、截面闭合（周长） | 不读模型 |
| `full` | 按 `--stages`/`--models` 分阶段计算 | 不带 `--selection-lock`，或锁与本次筛选不一致时，拒绝运行 |

只导入模块时不会产生副作用：numpy/trimesh 延迟到 `main` 里导入，计算只从 `if __name__ == "__main__"` 进入。

## 对 Codex 各项要求的处理

| Codex 要求 | v2 处理 | 仍需注意 |
|---|---|---|
| main 入口，默认仅检查 | `main()`，默认 `--mode check`；full 需要显式指定并带锁文件 | — |
| 解释器、依赖版本、代码/模型 hash 留证 | `clearance2_v2_env.json`：`sys.executable`、`sys.version`、平台、argv、cwd；`importlib.metadata` 版本，以及实际导入时的 `__version__`/`__file__`（numpy、trimesh、fcl、scipy、rtree、shapely）；GLB、本脚本、参数的 SHA256；一次 loadavg 快照 | 导入失败只记录然后退出，不安装。loadavg 只是快照，不能作为资源许可 |
| 非空与身份筛选 | 节点逐个保留，不再按名字合并。每个组件记录：来源节点 `node#k`、面数、顶点数、包围盒、有限性、watertight、绕向、体积、几何 SHA256、筛选理由；被拒组件抽样列出。以下情况报错：必需前缀无节点、筛选后为空、非有限坐标、超出组件数上限、场景尺寸不在 100～3000 mm。名字去下划线后重复的也列出 | 组件数上限（联轴器 4、滴水板 4、刚性件 64）是**待复核的猜测**。真正确认身份靠 check 输出加人工/Codex 复核，再生成锁文件 |
| 筛选与收敛组件一致 | C1 与收敛对照用同一个 `coupling` 角色（同一批锁定组件 ID）。每个组件额外标注原收敛判据“底Z>575”是否成立，用来暴露原版两套判据的差异 | 联轴器判据本身（Z 高≈18/20）沿用原版，其语义正确与否靠复核 |
| 分阶段原子落盘、失败/未计算状态 | `stages/<orig/cand>/<stage>.json`：先写 `running`，结束时写 `complete/partial/failed/not_computed`，失败时附错误与 traceback；同目录临时文件 → fsync → `os.replace`；SIGTERM/SIGINT 写 failed。`--resume` 只复用 `complete` 且代码/GLB/参数/选择/上游 C1 hash 全部一致的阶段。总表 `clearance2_v2_summary.json` 在 finally 中写；`allow_nan=False`，NaN/Inf 存成字符串 | **新增了 `partial` 状态**（Codex 原列表中没有），用于阶段已运行但含未计算子项（如 C5）。SIGKILL/断电时会留下 `running`，resume 会重算，但总表可能停在 running。输出文件名不再用旧的 `clearance2_results.json`，避免混淆 |
| 窗口线段裁剪而非筛顶点 | 截面线段按 x∈[PX−20, PX+20] 做 Liang–Barsky 裁剪，取截得端点的最大 Y；记录最佳层 Z、法向与 +Y 的夹角、窗口内多段线数、无接触层 Z。截面与 θ 无关，按 Z 缓存后再对 2D 旋转 | 7 个 Z 层仍是采样，不能证明连续刷面覆盖。R 的口径与原版相同，是“+Y 偏移 − PY”，不是径向距离。截面 `discrete` 是否包含闭合段，要靠 selftest 的周长检查实测确认 |
| None 默认 R=50 | 默认 `--c3-none-policy skip`：记为 `no_window_contact` 并计数。只有显式 `nominal50` 才用名义位，并标注“非贴合姿态”。用 `is None` 判断，不再用 `or`，合法 0 值不会被替换 | — |
| 负位移截断被隐藏 | C3 每个位姿记录 `dY_raw`、`dY_applied`、`clamped`；分组统计截断次数。`--c3-no-clamp` 可关闭截断 | 默认仍截断（保留原版语义），截断本身是否合理需要复核 |
| C2 全无接触时 `min([])` | 无可查询位姿时阶段记 `not_computed`，`worst` 返回 None | — |
| C3/C7 碰撞标志丢失 | 每个位姿保存 `state`、`surface_hit`、未取整的 `distance_mm`、包含信息；每组给出最差位姿（先看非 clear 状态，再看最小距离） | — |
| 0 距离不等于某一种状态 | 状态分为 `surface_intersect`、`contained`、`contact_within_tol`（不相交但 ≤1e-3 mm）、`clear_surface_but_containment_undeterminable`、`clear`、`error`；只有 `clear` 算间隙 | 1e-3 mm 容差是参数，没有依据库精度标定 |
| 体积包含判据 | FCL 表面相交与包含分开判定，两个方向都查。按连通组件做：先比较变换后的真实顶点包围盒（必要条件），再对**闭合实体**外层（watertight + 绕向一致 + 体积>0）用一个顶点做 `contains`（依据：表面不相交时，连通组件整体在内或整体在外）。外层不闭合时记为不可判定，不算通过 | `contains` 在本机依赖 rtree 等后端，版本未验证。包围盒检查对大网格每个位姿都要变换全部顶点，开销未测。示意鞋很可能不闭合，所以以鞋为外层的方向可能大量“不可判定”。这是如实结果，不是 bug |
| FCL BVH 每次重建 | 两侧 CollisionManager 各建一次，每个位姿只用 `set_transform` 设置相对变换 inv(Tb)·Ta | `in_collision_other`/`min_distance_other` 在本机 trimesh/fcl 版本上的行为没有实测，依赖 selftest |
| C1 测试域与边界 | 0.25 步长扫描后，在第一个非 clear 点前后**二分到 0.01 mm**，记录区间、二分次数，以及首个非 clear 之后是否又出现 clear（用来检查单调性假设）；测试域下端已非 clear、或域内始终 clear 时分别标明 | 边界仍是在离散/二分意义上得到的，不是连续证明 |
| 解析核对不能用固定文字 | `analytic_bbox`：由实际组件包围盒得出动件顶 Z、定件底 Z、接触 BZ 估计、顶/底组件 ID、XY 包围盒重叠量，并写明假设 | 包围盒重叠不等于实体投影重叠，只作交叉核对 |
| 设计间隙/公差不能混为实测 | 只有给出 `--design-gap` 和 `--tol-stack` 才计算可用上限，并标注为输入假设；没给就记 `not_computed` | — |
| C2 上界 506/526 预填 | 加入的 BZ 上界取自本模型 C1 的二分结果（有可用上限时优先用），来源写在 `bz_hi_source`；C1 不可用时不加，也不用常数补 | C2/C3 的 BZ、θ 列表仍是抽样测试域，结果中写明 |
| C5 常数冒充覆盖 | 删掉 507/527；鞋最高点、到轴心的 XY 距离从实际网格计算，BZ 上限引自 C1；**端刷有效接触与鞋尖覆盖明确记为 `not_computed`**，阶段状态为 `partial` | 见下文“未实现项” |
| 收敛对照只做原版 BZ505 | 两个模型都做；BZ 取本模型 C1 的 `last_clear_BZ − 5`；C1 未求得时记 `not_computed`，不退回 505。记录请求点数与实际点数；联轴器不全是闭合实体时，带符号距离记 `not_computed` | 0.5 mm 间距下点数和 `signed_distance` 开销可能较大，没测过 |
| 合成构型回归 | `--mode selftest` 已写好：5 个碰撞/包含构型和 2 个窗口构型，每项写 expect、actual、pass | 尚未运行。贴面构型的期望是两种状态之一，以实际库行为为准 |

## 显式未实现 / not_computed 项

1. **C5 端刷有效接触与鞋尖覆盖**：M7 C 形端刷的组件身份、刷毛有效长度、柔性变形模型和覆盖判据都没有定义。脚本固定输出 `not_computed`。
2. **C1 可用上限**：没有设计间隙和公差链输入时为 `not_computed`；给了也只是输入假设。
3. **连续扫掠 / 全行程**：C1/C2/C3/C7 都是有限位姿（C1 另有二分），不检查采样点之间的连续运动。
4. **刷毛变形与接触力**：C2/C3 沿用原版“刷毛尖面平移到窗口 R”的贴合假设，没有建刷毛变形、压力，也没有建左右镜像鞋（path2 已单独做过）。
5. **不可达区域**：只记录每个位姿没有接触的 Z 层，没有生成完整的不可达面积图。
6. **非闭合网格的包含判定**：外层不闭合时只能记“不可判定”，没有做修补或体素化。
7. **原 78 个文件哈希的全量复核**、08/09/10/12/13 文档、候选剖面：本轮都没做。
8. **组件语义**：刚性件/刷毛的划分、联轴器判据、`PX/PY/BZ0/R=50` 常数都沿用原脚本，没有独立核实。v2 只是把它们写进输出，交给复核。

## 请 Codex 重点复核

- 状态定义是否接受新增的 `partial`；`clear_surface_but_containment_undeterminable` 是否应该一律按不通过处理（当前做法）。
- 包含判定的推理（表面不相交 ⇒ 连通组件整体在内或在外 ⇒ 一个顶点足以判定）是否成立；FCL 对开口网格的“表面相交”结果能不能信。
- C3 默认保留负位移截断是否合理。
- 组件数上限、单位自检阈值（100～3000 mm）、容差 1e-3 mm、二分容差 0.01 mm 这些参数。
- 锁文件流程：先 check，复核 `selection_manifest.json` 后，把 `selection_lock_candidate.json` 复制为锁，full 时逐项比对组件 ID 与几何 hash。

## 建议的后续顺序（需 Codex 复核及用户/川科特执行方协调后才执行）

1. Codex 复核源码，按意见修改。
2. 单独运行 `--mode selftest`（不读模型）。
3. 运行 `--mode env`，再运行 `--mode check`（会读模型；先核内存和负载，并与川科特 4K 执行方协调）。复核选择清单后生成锁文件。
4. 用 `--mode full --quick --models orig` 跑有限位姿小样本；通过后再考虑分阶段完整计算。

示例命令仅供复核（本轮没有执行）：

```
python3 -I 第二批/scripts/clearance2_v2.py --mode selftest --out <新输出目录> --create-out
python3 -I 第二批/scripts/clearance2_v2.py --mode check --orig V5洗鞋机-3D模型文件/shoe-washer-v5.glb --cand V5_R2整改候选/第二批/model/shoe-washer-v5.glb --out <新输出目录>
```

（原 GLB 路径是按目录列表推断的 `V5洗鞋机-3D模型文件/shoe-washer-v5.glb`，原版 10 月 22 日实际使用的是哪个文件没有记录；check 会记录本次所用文件的 SHA256。）

## 约束遵守

本轮没有：运行几何/性能/合成测试，渲染，调用媒体模型，修改模型或全局配置，恢复自动化，启动后台计算，也没有触碰川科特的锁、STOP 或进程。新版代码完成，**不等于** R2 间隙、覆盖、清洗或量产问题已经解决。

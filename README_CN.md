# skill-hand-pose-rbnx

*[English](./README.md)*

`robonix.skill.hand_pose` —— 让六轴灵巧手展示安全的静态手势（`open` 张开、
`fist` 握拳、`point` 指向、`peace` 比耶、`three` 三指、`thumbs_up` 点赞、
`six` 六/打电话、`claw` 半抓、`relaxed` 放松），保持指定时间后回到张开。
仅一个 MCP 工具，只动手。

按当前 Robonix 技能包规范开发：

- `package_manifest.yaml` 显式声明技能契约 `transport: mcp`；
- 生命周期 Driver（`robonix/lifecycle/driver`）由框架自动提供，manifest 中省略；
- `scripts/build.sh` / `scripts/start.sh` 自带 uv venv + `rbnx codegen --mcp`；
- `on_deactivate` / `on_shutdown` 关闭原生 gRPC 通道，`on_shutdown` 返回 `Ok()`；
- 技能是纯消费者：经 atlas 发现任意实现标准 `robonix/primitive/hand/*` 契约的
  六轴手部 primitive，通过 gRPC 驱动。

## 能力

| 能力约定 | 传输 | 作用 |
|---|---|---|
| `robonix/skill/hand_pose/show_gesture` | MCP | 展示一个静态手势并保持 `hold_s` 秒（默认 2，上限 10），然后手张开 |

完整调用语义与姿势表见 [`CAPABILITY.md`](./CAPABILITY.md)。

### 手势

| 手势 | 别名 | 外观 |
|---|---|---|
| `open` | `paper` | 五指张开 |
| `fist` | `rock` | 四指轻握、拇指中立 |
| `point` | `one` | 食指伸直，中/无名/小指弯曲 |
| `peace` | `scissors`、`victory`、`two` | 食指+中指伸直，无名/小指弯曲 |
| `three` | — | 食指+中指+无名指伸直，小指弯曲 |
| `thumbs_up` | `thumb_up`、`like` | 拇指伸直，四指轻握 |
| `six` | `shaka`、`phone`、`call_me` | 拇指+小指伸直，食指/中指/无名指弯曲 |
| `claw` | `half_grip` | 四指半弯 0.4，拇指微收 |
| `relaxed` | `rest` | 四指轻弯 0.3 放松态 |

所有姿势均为**保守姿势**：`thumb_rotate` 恒为 `0`（拇指不横扫掌心），
`thumb_bend ≤ 0.2`，四指弯曲不超过 `0.8`（不硬顶机械限位，无捏合/自接触姿势）。
数值为各轴归一化 `[0,1]`（`0` = 张开/伸直，`1` = 弯曲/收拢）。

## 运行时依赖

技能是纯消费者，`on_activate` 经 atlas 发现并连接手部 primitive，全程 gRPC：

| 原语 | 用到的契约 |
|---|---|
| 任意六轴手部 primitive（`robonix/primitive/hand`） | `hand/info`、`hand/move_joint` |

原语未上线时 `on_activate` 返回 `Deferred` 等待重试。轴名来自 `hand/info`，按
角色映射到标准六轴（拇指弯曲、拇指旋转、食指、中指、无名指、小指），与 primitive
返回的轴顺序无关。

## 配置

无。manifest 中传 `config: {}`。

## 构建与启动

```bash
# 在本仓库根目录：
bash scripts/build.sh
PYTHONPATH=. python3 -m unittest discover -s tests -v
rbnx validate .

# 在部署清单中引用（如 robot-inspire-rh56/robonix_manifest.yaml）：
#   skill:
#     - name: hand_pose
#       url: https://github.com/syswonder/skill-hand-pose-rbnx
#       branch: main
#       config: {}
```

`rbnx boot` 后技能停在 `INACTIVE`，首次 MCP 调用（经 executor/pilot）触发
`CMD_ACTIVATE`——这是预期状态。

## 安全

- 归一化目标由手部 primitive 按本体限位解释（`axis_angle_ranges` 及 manifest
  配置中的力/速度上限），意外接触会被力限保护。
- 手势为空载静态姿势，开始前确认手周围无干涉。
- 保持结束、中途出错、`on_deactivate` 都会把手命令到完全张开。
- 复用/真机执行前须经操作者确认。

## 目录

```
package_manifest.yaml   config.spec   CAPABILITY.md   README.md   README_CN.md   LICENSE
scripts/{build.sh, start.sh}
capabilities/{show_gesture.v1.toml, lib/hand_pose/srv/ShowGesture.srv}
hand_pose_skill/{__init__.py, main.py, primitive_clients.py, poses.py}
tests/test_hand_pose.py
```

## License

MulanPSL-2.0（见 `LICENSE`）。

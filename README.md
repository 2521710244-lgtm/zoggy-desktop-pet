# 这狗桌宠（ZOGGY）

一款在 Windows 桌面上陪伴你的非商业桌宠。它会回应鼠标互动，也能陪你专注、提醒喝水休息和管理待办。

**[⬇ 下载最新版 Windows 桌宠](https://github.com/2521710244-lgtm/zoggy-desktop-pet/releases/latest/download/ZhegouDesktopPet.exe)** · [发布记录](https://github.com/2521710244-lgtm/zoggy-desktop-pet/releases)

**角色版权：©️这狗ZOGGY**。原作者为 JiAH（小酒），感谢作者允许本陪伴型桌宠项目使用「这狗」形象。[官方角色介绍及作品链接](https://www.sina.cn/news/detail/5078587936604316.html)

**代码许可为 [MIT License](LICENSE)**。MIT 仅覆盖本项目原创程序代码及相关技术文档，不授予「这狗」的角色形象、名称、商标、表情包、衍生动画素材或其他 IP 权利。

## 桌宠互动演示

![实际桌宠互动效果：待机、鼠标靠近、送花、点击反馈、走动、睡觉和专注](interaction-preview.gif)

待机时搓搓手、摇尾巴；鼠标靠近会打招呼，频繁靠近会送花。点击触发表情，闲置后会睡觉，专注时播放工作动画。

## 功能一览

![实际运行界面：桌面信息、右键菜单、喝水提醒、专注计时和待办事项](feature-preview.png)

| 功能 | 操作 |
| --- | --- |
| 鼠标互动 | 左键点击、拖动、靠近桌宠 |
| 桌面信息 | 右键控制时间、天气、CPU 和内存显示 |
| 喝水、久坐提醒 | 右键打开提醒设置，自定义时间、间隔和稍后提醒 |
| 待办事项 | 创建一次性或重复提醒，也可标记完成 |
| 专注模式 | 自定义专注时长，计时结束后提醒休息 |
| 退出桌宠 | 右键选择退出桌宠 |

以上截图和动图由本桌宠运行界面制作，使用演示设置与数据，版权 ©️这狗ZOGGY，仅用于本非商业桌宠项目的功能展示；不得将其中的 IP 形象单独导出或用于其他用途。

## 授权约定

- 角色授权为非独占，限本陪伴型桌宠项目的非商业用途。项目禁止收费、广告、带货、周边售卖和其他盈利行为。
- 程序代码的开源许可仅适用于代码。角色图片及动画版权由相应权利人保留，禁止单独导出、转发或交由第三方另作他用。
- 保留 IP 的核心形象特征，进行动画和抠图处理时遵守作者要求。如作者提出形象调整意见，配合修改。
- 项目主页和 README 的显著位置保留作品链接与版权标注。

本仓库公开 Python 源码和构建脚本。通用代码可按 MIT 许可使用；带有「这狗」形象的陪伴型桌宠项目必须遵守上述角色授权约定。原始表情、动画帧及包含角色素材的 EXE 保存在本地的 Git 忽略目录。完整桌宠 EXE 通过 GitHub Releases 免费分发，供用户在本陪伴型桌宠项目的非商业授权范围内使用。

## 下载与运行

**[直接下载 Windows 桌宠（EXE）](https://github.com/2521710244-lgtm/zoggy-desktop-pet/releases/latest/download/ZhegouDesktopPet.exe)** · [查看最新版本及更新说明](https://github.com/2521710244-lgtm/zoggy-desktop-pet/releases/latest)

下载后在 64 位 Windows 10/11 中双击运行即可，无须安装 Python。EXE 已内置桌宠运行所需的角色动画，不需要额外下载图片或素材。

### 从源码运行

源码开发建议使用 Python 3.13。

本地已有动画素材的用户可以双击打包成品 `dist/ZhegouDesktopPet.exe`，或在项目根目录（即包含 `main.py` 的目录）安装依赖并运行 Python 版本。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

从 GitHub 获取的源码不含受授权限制的角色素材。要运行带「这狗」形象的版本，须先依法取得对应素材并获得本项目用途所需的许可，将 E02、E04、E06、E07、F01、F02、G01、I01、I02、I03、I04 原图放入 `assets/candidates/raw/`（文件名采用编号加图片扩展名），再按下文生成动画。生成脚本针对本项目选用的图像构图制作，使用其他图片时需要调整对应参数。

桌宠支持鼠标拖拽、随机移动、时间、天气、CPU 和内存信息显示，以及喝水、休息、待办和专注计时。设置和素材保存在本项目独立的目录中。
双击 EXE 时，个人设置保存到 `%LOCALAPPDATA%\ZhegouDesktopPet\settings.ini`。

## 动画设计

| 状态 | 原始图片 | 行为与时长 |
| --- | --- | --- |
| 待机 | E04 | 双手交替上下搓动，尾巴轻轻摇晃，1.2 秒循环 |
| 鼠标靠近 | E02 | 左右镜像，轻微浮动，显示 1.6 秒 |
| 第三次及之后的靠近 | I02 | 最近 60 秒内达到三次进入检测范围时捧花，显示 1.6 秒 |
| 点击 | G01、I01 | 播放 G01 0.5 秒，再播放 I01 1 秒，随后进入待机 |
| 随机移动 | I03 | 走动双姿态交替四次，尾巴摇动，1.8 秒后到达目标 |
| 自动睡觉 | I04 | 保留 Z Z，两秒的轻微呼吸循环 |
| 专注 | F01、F02 | 根据自定义专注时间，在前半段和后半段自动切换，并轻摇领带及可见的尾巴 |
| 喝水提醒 | E07 | 提醒窗口显示期间使用 |
| 休息提醒 | E06 | 提醒窗口显示期间使用，包括专注结束后的休息 |
| 待办提醒 | E02 | 提醒窗口显示期间使用 |

走路使用原图的四肢控制点生成平滑交替姿态，保持头部和尾巴朝向，尾巴独立轻微摆动。

原图和来源记录位于本地 `assets/candidates/`。当前使用的透明动画共 110 张 PNG 帧。

## 动画制作与播放原理

`build_animations.py` 先识别原图蓝底并由四周连通区域抠出背景，保留角色内部的相近颜色、绘画笔触和指定装饰。
随后通过局部软变形、靠近表情镜像、轻微平移和缩放制作透明 PNG 序列。原始素材不被覆盖。

重新生成动画需安装图像处理依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-animation.txt
.\.venv\Scripts\python.exe build_animations.py
```

每组动画的源图编号、PNG 路径和每一帧的毫秒数记录在 `assets/local/zhegou/animations.json`。
`sprite_animation.py` 加载这些透明图并缓存，使用单调时钟和 Qt 定时器播放。随机移动的位置与行走帧共用 1800 毫秒时间轴。
`main.py` 使用最近 60 秒内的鼠标进入记录选择 E02 或 I02；`work_mode.py` 根据专注剩余时间选择 F01 或 F02；`reminders.py` 根据提醒类型选择相应形象。

## 打包

首次构建需另外安装打包依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ZhegouDesktopPet.spec
```

PyInstaller 将运行程序和透明动画素材打包为单个 EXE。原始候选照片、用户个人设置和构建中间文件不会被纳入成品。

# 本地免版权行业空镜素材池（broll_library）

将你常用或筛选过的无版权实拍视频（`.mp4` / `.mov`）与高清摄影配图（`.jpg` / `.png`）按行业子目录放入此处，例如：
- `fitness/`：高端健身房、力量训练、体测咨询等空镜
- `city/`：深圳 CBD 夜景、写字楼延时、商业街区空镜
- `office/`：企业会议室、创业团队协作、老板签单谈判空镜
- `ai-tech/`：多屏终端、数据分析工作站、AI 交互实拍

`make_video.py stock` 在检索时会**优先匹配本地素材池**（零网络延迟且画质可控），然后再依次回退 Pexels / Pixabay（配置 `.env`）与免 Key Wikimedia / Openverse。

可选在 `index.json` 中为素材补充中英文检索标签与版权说明。

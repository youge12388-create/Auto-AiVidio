# T 类：公共领域素材（41 种）

[← 选风格索引](../index.md) · [提示词方法](../prompting.md) · [用素材做视频](../materials.md) · [技术标签](../tags.md)

画面里用到真实的录像、录屏、照片或数据。本仓库的样片只用公共领域素材（NASA、美国国会图书馆、NOAA、Natural Earth、Project Gutenberg、archive.org 上标为公共领域的），出处和许可逐份记在样片的 `assets.json` 里；你自己做时换成自己的素材即可。按内容类型排列，每个条目标出用到了哪几种素材。

每个条目依次是：样片缩略图、一句可直接复制的风格提示词、内容类型、素材、适合讲什么、技术标签、参考链接。提示词只描述做法，素材换成你手上的那份。

<a id="T-001"></a>

## T-001 数据实体化

![数据实体化](../images/T-001.jpg)

```text
用「数据实体化」做法：一张真实照片先铺满画面慢慢推近，再退到一侧让出空间；另一侧把真实数据表的每一行变成一根立体方柱（正面、顶面、侧面三种明度），按时间顺序一根根落下长高，颜色随数值从冷变暖，大号等宽数字跟着当前那根计数，旁白说到关键数字时正好长到那里，结尾打出变化幅度，角落小字写清照片和数据的出处。
```

- 内容类型：知识科普讲解
- 素材：照片 · 数据
- 技术类型：数据可视化 · 照片运镜
- 适合：科普、气候和环境、长期趋势
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-001/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-001)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/data-physical/STYLE.md)

<a id="T-002"></a>

## T-002 口播剪辑 + 花字

![口播剪辑 + 花字](../images/T-002.jpg)

```text
用「口播剪辑 + 花字」：把一段访谈或口播的原片按句子剪成几段跳切，每换一句交替推近和拉回景别，像两台机位来回切，切点闪一帧白；每句挑一个关键词做成弹出的超粗大字（黑色粗描边、轻微倾斜和晃动、颜色一句一换），底部是逐句的描边字幕，顶部一条标题牌和进度条。原声为主，配乐压得很低。
```

- 内容类型：口播 / 数字人
- 素材：录像
- 技术类型：剪辑与字幕
- 适合：知识口播、访谈切片、短视频带观点
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-002/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-002)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[原帖 @sab8a](https://x.com/sab8a/status/2103144778481475686)

<a id="T-003"></a>

## T-003 复古产品广告

![复古产品广告](../images/T-003.jpg)

```text
用复古印刷广告的版式做带货短片：米色纸底，产品的老照片加白边和投影贴在版面上缓慢推镜，手绘感的红圈圈住产品，引线拉出黄底黑字的圆角卖点贴纸并弹出；旁边是一大一小两行卖点文案，接一段「今天还这么用」的录像，最后是圆形裁切的产品卡和锯齿星形「上新」标，底部跑马灯滚卖点。
```

- 内容类型：产品广告和带货
- 素材：照片 · 录像
- 技术类型：照片运镜 · 剪辑与字幕
- 适合：产品介绍、老物件新卖点、品牌历史
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-003/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-003)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：—

<a id="T-004"></a>

## T-004 倒计时分屏

![倒计时分屏](../images/T-004.jpg)

```text
用「倒计时分屏」：画面从中间劈开，一边是事件现场的录像，一边是照片上压着几乎占满半屏的倒计时数字，每过一秒数字放大一下再换；归零时打出大号英文口号，录像铺满全屏；接着画面分成三格依次滚进来，每格一个关键数字从 0 数到真值；最后一张照片压暗，落两行口号和日期。
```

- 内容类型：品牌宣传片
- 素材：录像 · 照片 · 数据
- 技术类型：剪辑与字幕 · 数据可视化
- 适合：发布会、发射和开幕、品牌节点
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-004/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-004)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/countdown/STYLE.md)

<a id="T-005"></a>

## T-005 默片字幕卡重剪

![默片字幕卡重剪](../images/T-005.jpg)

```text
用默片字幕卡重剪老电影讲一个小故事：镜头之间插入深底双线花边的中文字幕卡，衬线大字，一张卡只说一句；影片段落可以加速或放慢，统一加棕褐色调、每帧亮度轻微闪烁、片门上下晃一两个像素、随机划痕灰尘和暗角，竖屏时影片放中间、上下黑边写第几幕；配乐用钢琴，加放映机的咔哒声。
```

- 内容类型：短剧 / 动漫剧 / 故事
- 素材：录像
- 技术类型：剪辑与字幕
- 适合：老电影新讲、短故事、历史趣闻
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-005/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-005)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：—

<a id="T-006"></a>

## T-006 轨道 MV

![轨道 MV](../images/T-006.jpg)

```text
用电影感音乐 MV 的剪法：两三段风景录像和一张照片按节拍切换，切点闪一帧暖白、叠一层缓慢移动的橙色漏光，横屏加 2.39:1 遮幅；歌词左下对齐（竖屏居中），一字一字从下往上浮出，主句粗、副句细，句尾慢慢淡掉；结尾在照片上落中英文片名，全片加细颗粒。
```

- 内容类型：音乐 MV
- 素材：录像 · 照片
- 技术类型：节拍对齐剪辑 · 剪辑与字幕
- 适合：歌曲、氛围短片、旅行和风景剪辑
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-006/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-006)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：—

<a id="T-007"></a>

## T-007 卫星地图简报

![卫星地图简报](../images/T-007.jpg)

```text
用「卫星地图简报」：深蓝底上用真实海岸线数据画出底图和经纬网，事件的真实轨迹数据一点点画出来，线宽和颜色随强度变化，当前点画成旋转的符号、关键地点有脉冲圈；旁边的读数卡跟着轨迹刷新时间、数值和等级标签，后半段换成卫星或现场照片滑进来；外框是新闻台式的红色标签、标题条、出处跑马灯和跟旁白走的字幕。
```

- 内容类型：新闻资讯解说
- 素材：照片 · 数据
- 技术类型：数据可视化
- 适合：灾害和天气新闻、航线和迁徙、事件复盘
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-007/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-007)
- 风格包：[packs/news-brief/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/packs/news-brief)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/satellite-briefing/STYLE.md)

<a id="T-008"></a>

## T-008 档案灯箱

![档案灯箱](../images/T-008.jpg)

```text
用「档案灯箱」：几张历史底片或照片加白边，略微歪斜地摆在中间亮、四周暗的乳白色灯箱上，镜头在它们之间平移；每张停下时一枚黑框放大镜慢慢滑到细节上，镜片里是放大两倍的画面；左上角一张档案卡用打字机效果打出馆藏编号、年份和摄影者，底部衬线字幕跟着旁白。
```

- 内容类型：纪录片和纪实
- 素材：照片
- 技术类型：批注与前后对比 · 照片运镜
- 适合：历史纪录、人物和档案、博物馆藏品
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-008/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-008)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/archive-lighttable/STYLE.md)

<a id="T-009"></a>

## T-009 活体录屏

![活体录屏](../images/T-009.jpg)

```text
用「活体录屏」：真实操作的录屏放在圆角窗口里，镜头跟着鼠标自动推近到正在操作的区域、操作完再拉回全景；鼠标指针由代码按记录的坐标重画，点击时有涟漪，每一步在角落标出步骤号和一句说明；旁白讲当前步骤，字幕跟着走，背景是柔和的渐变。
```

- 内容类型：教程和录屏演示
- 素材：录屏
- 技术类型：录屏增强
- 适合：软件教程、产品演示、操作说明
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-009/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-009)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/living-screencast/STYLE.md)

<a id="T-010"></a>

## T-010 延时城市交响

![延时城市交响](../images/T-010.jpg)

```text
用「延时城市交响」：开场是夜间城市灯火的延时录像，加速播放并叠一层光晕；一道暖色光带扫过后切到一张城市的老照片，棕褐色调加慢推；再一道光带扫过，切到黑底的世界地图，按真实的城市数据从大到小一颗颗点亮光点，亮度和大小跟人口走，最大的几座标上英文名，底部数出合计人口。
```

- 内容类型：旅行和城市
- 素材：录像 · 照片 · 数据
- 技术类型：数据可视化 · 剪辑与字幕
- 适合：城市、旅行目的地、人口和发展
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-010/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-010)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/city-symphony/STYLE.md)

<a id="T-011"></a>

## T-011 体育战术板

![体育战术板](../images/T-011.jpg)

```text
用「体育战术板」：深绿网格底板上，把连拍照片的每一格切出来当动画播，像转播里的回放——先正常速度，再标「慢动作」放慢，最后「定格」在关键一格；定格后用黄色白板笔画出虚线地面、圈住要看的部位、画箭头，旁边的解说板先抛问题再给答案和几个数字；结尾把所有格排成一条胶片，关键格加黄框。
```

- 内容类型：体育赛事
- 素材：照片
- 技术类型：批注与前后对比
- 适合：体育动作分析、比赛复盘、运动科普
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-011/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-011)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/telestrator/STYLE.md)

<a id="T-012"></a>

## T-012 绘本翻页

![绘本翻页](../images/T-012.jpg)

```text
用儿童绘本的翻页做法：奶油色纸底上摊开一本书，左页放插图、右页放一行童趣字体的大字（竖屏上图下字）；插图轻轻呼吸、左右摇摆，像纸偶；翻页时书页绕中线横向翻转一次；文字跟着旁白一字一字从浅灰变成橘色并轻轻跳动，页脚写页码。
```

- 内容类型：儿童绘本动画
- 素材：照片
- 技术类型：照片运镜
- 适合：儿童故事、睡前故事、亲子科普
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-012/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-012)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：—

<a id="T-013"></a>

## T-013 发射多机位同步

![发射多机位同步](../images/T-013.jpg)

```text
用「发射多机位同步」：同一次发射的几路机位录像各自从不同时刻开始，先用各路的现场声音做互相关，算出每路差几秒，把它们放到同一条时间线上（片头把几条声波对齐的过程画出来，标出算得的偏移）；然后按统一的倒计时切换机位：近景点火、塔架冲出火焰、远景升空，右上角一直是同一个任务时钟；最后换到跟踪镜头，叠上飞船的真实飞行轨迹（地月之间的路线、距地距离和速度读数随轨迹走），时间压缩着播完整个任务。
```

- 内容类型：纪录片和纪实
- 素材：录像 · 数据
- 技术类型：多机位同步 · 传感器与轨迹叠加
- 适合：发射和赛事的多机位回放、纪录片的重大时刻、带数据的活动回顾
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-013/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-013)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[NASA 影像库：Artemis I Isolated Launch Views](https://images.nasa.gov/details/KSC-20221116-MH-AJN01-0001-Artemis_I_Isolated_Launch_Views-3314595) · [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/)

<a id="T-014"></a>

## T-014 讲义转片

![讲义转片](../images/T-014.jpg)

```text
用「讲义转片」：把一份公开手册的几页做成培训短片——页面像纸一样放在浅灰工作台上，代码读这一页的文字层，找到要讲的那句话在页面上的位置，荧光笔从左到右划过去，镜头推近；接着把这句话抽出来做成大号引文卡（原文加中文译文，注明页码）；图示页按讲解顺序逐块圈出、编号，旁边配一行中文要点；结尾三条要点和出处。
```

- 内容类型：企业培训和课件
- 素材：照片 · 数据
- 技术类型：文稿转片
- 适合：新人培训、制度和手册解读、论文和报告速读
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-014/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-014)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[NASA Systems Engineering Handbook Rev 2（NTRS）](https://ntrs.nasa.gov/citations/20170001761)

<a id="T-015"></a>

## T-015 年度数据回顾

![年度数据回顾](../images/T-015.jpg)

```text
用「年度数据回顾」：一套模板加一张数据表，每一行出一条「年度回顾」短片——太空中的地平线照片做底，大号年份翻牌，全球气温距平的数字滚动到位、写出「有记录以来第几热」，下面一条 1880 年以来的柱状图把这一年点亮，旁边是这一年的二氧化碳浓度；换一行数据就是另一条。样片里依次播三条，最后把三条排成一排，标出「同一模板，3 行数据」。
```

- 内容类型：年度回顾和数据总结
- 素材：数据 · 照片
- 技术类型：模板化批量生成 · 数据可视化
- 适合：年度报告、年终总结、按城市或门店批量出片
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-015/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-015)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[NASA GISS GISTEMP](https://data.giss.nasa.gov/gistemp/) · [NOAA Mauna Loa CO₂](https://gml.noaa.gov/ccgg/trends/data.html)

<a id="T-016"></a>

## T-016 访谈金句竖屏

![访谈金句竖屏](../images/T-016.jpg)

```text
用「访谈金句竖屏」：一段一分钟左右的横屏访谈，先做语音转文字拿到逐词时间，再给每句打分（金句词、长度合适、口头禅少），挑出最好的三句；句子里的「嗯」「你知道」「有点像」和句首的「所以」按词的时间段删掉，剩下的词连成剪辑表。画面先过一遍文字稿：选中的句子高亮、删掉的词划红线；再出竖屏成片——人脸检测的轨迹带着 9:16 裁切框跟着人走，每个跳剪处交替放大一点遮住接缝，逐词弹出的大字幕下面配一行中文翻译，最后一张金句卡收尾。
```

- 内容类型：播客和访谈可视化
- 素材：录像 · 数据
- 技术类型：文字稿剪辑 · 高光切片 · 自动改画幅
- 适合：播客切片、访谈短视频、发布会金句、课程精华
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-016/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-016)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [MediaPipe 人脸检测](https://ai.google.dev/edge/mediapipe/solutions/vision/face_detector) · [NASA 影像库](https://images.nasa.gov/)

<a id="T-017"></a>

## T-017 体操骨骼示范

![体操骨骼示范](../images/T-017.jpg)

```text
用「体操骨骼示范」：一段老的体能训练示范片，逐帧跑人体姿态估计，拿到骨骼点和人像分割遮罩；画面里有两个人时取身体最横的那个（做俯卧撑的人）。人像按遮罩抠出来放进代码画的训练室，叠上骨骼线、肘部角度弧、按「肩—髋—踝」直不直变色的躯干线；肘角先低于 100° 再回到 150° 以上记一次，计数牌跟着跳，下方一条肘角曲线画出两条阈值线，动作走样时弹出纠正提示，结尾给出次数和平均幅度的小结。
```

- 内容类型：健康和运动指导
- 素材：录像 · 数据
- 技术类型：追踪与姿态叠加 · 抠像合成
- 适合：健身教学、动作纠正、体育课件、康复训练示范
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-017/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-017)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[MediaPipe Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) · [Internet Archive：DoD 影片](https://archive.org/details/gov.dod.dimoc.614892)

<a id="T-018"></a>

## T-018 照片深景推镜

![照片深景推镜](../images/T-018.jpg)

```text
用「照片深景推镜」：一张老的风景照，先用单目深度估计出一张深度图（白近黑远），片元着色器按每个像素的深度反推它在镜头移动后该在的位置——近处挪得多、远处挪得少，迭代几次补上遮挡——一张静照就有了推近加环绕的立体运镜。品牌标题放在天空和山峰之间那一层，从山后升起、被山尖挡住；中段一道扫光把画面换成深度图，让人看到照片被拆成了远近层；结尾回拉，压暗出虚构户外品牌的落版。横屏加 2.39 电影遮幅。
```

- 内容类型：品牌宣传片
- 素材：照片 · 数据
- 技术类型：分层视差与投影
- 适合：品牌片开场、文旅宣传、老照片纪录片、相册回忆
- 技术（已验证）：WebGL2 · GLSL · Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-018/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-018)
- 技术（建议）：WebGL2 · GLSL · Canvas 2D · Playwright · ffmpeg
- 参考：[Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2) · [美国国家档案馆 Ansel Adams 照片](https://catalog.archives.gov/id/519904)

<a id="T-019"></a>

## T-019 营养成分对比

![营养成分对比](../images/T-019.jpg)

```text
用「营养成分对比」：三张公共领域、CC0 的食物照片（苹果、香蕉、牛油果）各占一栏，缓慢推近；下面套同一套条形图，数据取自美国农业部 FoodData Central 的每 100 克营养成分——热量、脂肪、碳水、膳食纤维、蛋白质、钾逐项长出来，每一项最高的那栏亮起；最后一项写出一句结论，角落注明数据来源。
```

- 内容类型：美食
- 素材：照片 · 数据
- 技术类型：数据可视化 · 照片运镜
- 适合：营养科普、菜单和食材对比、健康饮食账号
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-019/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-019)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[USDA FoodData Central](https://fdc.nal.usda.gov/)

<a id="T-020"></a>

## T-020 对局复盘

![对局复盘](../images/T-020.jpg)

```text
用「对局复盘」：用 CC0 三维模型（木箱、油桶）在 Three.js 里搭一块俯视的竞技场，按一份虚构的对局数据表回放两队六名选手的走位，身后拖着轨迹；击杀发生时标出位置、时间线上落下一个点、数据面板的击杀和伤害跳动；关键一刻暂停，像解说用的战术板一样画圈、画箭头，再把「实际走位」和「建议走位」左右对比。
```

- 内容类型：游戏和电竞
- 素材：三维模型 · 数据
- 技术类型：数据可视化 · 批注与前后对比
- 适合：电竞复盘、战术教学、比赛数据解说
- 技术（已验证）：Three.js · WebGL · Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-020/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-020)
- 技术（建议）：Three.js · WebGL · Canvas 2D · Playwright · ffmpeg
- 参考：[Poly Haven](https://polyhaven.com)

<a id="T-021"></a>

## T-021 环绕实景重建

![环绕实景重建](../images/T-021.jpg)

```text
用「环绕实景重建」：把 CC0 大理石半身像放在庭院基座上，用 Blender 沿环绕轨道渲染 36 张多视角照片和一段 30fps 环绕镜头并导出精确相机位姿；同一套位姿先在原片上投影地面标定圆环、基座轮廓和 3D 空间 AR 标注卡片，再用 Brush 从 36 视角训练出 3D 高斯点云；中段一道青金色竖向扫光把实景录像切进 Three.js 实时渲染的 3D 高斯点云和 36 机位视锥环；后段脱离原拍摄轨道，自由拉升俯拍漫游全场景，最后压暗落版并保留出处署名。
```

- 内容类型：旅行和城市
- 素材：录像 · 照片 · 数据
- 技术类型：实景三维重建 · 相机反求与 AR 叠加
- 适合：城市地标与博物馆文物展示、文旅空间巡礼、建筑与展陈 AR 导览、3DGS 技术演示
- 技术（已验证）：Blender · Three.js · WebGL · Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-021/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-021)
- 技术（建议）：Blender · Three.js · WebGL · Canvas 2D · Playwright · ffmpeg
- 参考：[Poly Haven：Marble Bust 01](https://polyhaven.com/a/marble_bust_01) · [Brush (3D Gaussian Splatting)](https://github.com/ArthurBrussee/brush)

<a id="T-022"></a>

## T-022 文字穿插主体景深

![文字穿插主体景深](../images/T-022.jpg)

```text
用「文字穿插主体景深」：保留真实动态实拍底片，按逐帧人物前景遮罩做羽化处理，在「原实拍背景 → 巨型动态粗体排版大字 → 真实前景主体」之间进行三层夹心合成；巨型英文字与中文大标题从主体背后缓缓升起并伴随柔和微光，运动员起落动作实时干净地遮挡背后文字，营造电影感景深开场。
```

- 内容类型：健康和运动指导
- 素材：录像 · 数据
- 技术类型：抠像合成 · 剪辑与字幕
- 适合：电影感开场、运动与健身大片、人物纪录片片头、短视频爆款钩子
- 技术（已验证）：NumPy · Skia · ffmpeg
- 样片代码：[samples/T-022/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-022)
- 技术（建议）：NumPy · Skia · ffmpeg
- 参考：[FedFlix 公共领域体能训练片（Internet Archive）](https://archive.org/details/gov.dod.dimoc.302559)

<a id="T-023"></a>

## T-023 实拍物体追踪呼出标注

![实拍物体追踪呼出标注](../images/T-023.jpg)

```text
用「实拍物体追踪呼出标注」：对 NASA 火箭夜间升空实拍录像逐帧做像素级高亮核心追踪与平滑滤波，导出精确坐标轨迹 `track.json`；代码在移动目标上实时绘制旋转锁定靶框，拉出一条自动避让画面边缘的锐利折线指引线，末端弹出半透明暗色玻璃参数呼出卡，同步刷新像素坐标、估算高度与运动速度。
```

- 内容类型：知识科普讲解
- 素材：录像 · 数据
- 技术类型：追踪与姿态叠加 · 数据可视化
- 适合：汽车与硬件拆解测评、航天与工业科普、建筑与探店实拍 AR 标注
- 技术（已验证）：NumPy · Skia · ffmpeg
- 样片代码：[samples/T-023/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-023)
- 技术（建议）：NumPy · Skia · ffmpeg
- 参考：[NASA Artemis I 影像库](https://images.nasa.gov/details/KSC-20221116-MH-AJN01-0001-Artemis_I_Isolated_Launch_Views-3314595)

<a id="T-024"></a>

## T-024 文献与财报 3D 荧光笔扫读

![文献与财报 3D 荧光笔扫读](../images/T-024.jpg)

```text
用「文献与财报 3D 荧光笔扫读」：把真实公共领域文献扫描页在 CSS 3D 透视景深桌面上斜向错落铺开，虚拟镜头平滑做 3D 俯仰推近与段落摇移；亮黄色半透明正片叠底荧光笔笔触实时从左到右划过原文核心条款，画面左下角同步浮起 Vox 调查风炭黑亮黄边框中文批注卡与出处页码。
```

- 内容类型：新闻资讯解说
- 素材：照片
- 技术类型：文稿转片 · 照片运镜
- 适合：深度调查与新闻解说、上市公司财报与研报精读、历史档案与论文拆解
- 技术（已验证）：HTML/CSS · Motion · Playwright · ffmpeg
- 样片代码：[samples/T-024/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-024)
- 技术（建议）：HTML/CSS · Motion · Playwright · ffmpeg
- 参考：[NASA Systems Engineering Handbook Rev 2（NTRS）](https://ntrs.nasa.gov/citations/20170001761)

<a id="T-025"></a>

## T-025 曲线变速卡点混剪

![曲线变速卡点混剪](../images/T-025.jpg)

```text
用「曲线变速卡点混剪」：对 NASA 国际空间站地球轨道实拍视频按平滑非线性速度曲线做时间重映射——在 0.35x 极慢镜头蓄力与 4.2x 极速冲刺之间丝滑切换，加速峰值自动叠加多帧快门运动模糊、踩拍微缩放与轻微闪白，画面底部叠加专业剪辑器风格的实时 Speed Ramp 速度曲线与瞬时倍速读数 HUD。
```

- 内容类型：旅行和城市
- 素材：录像
- 技术类型：节拍对齐剪辑 · 剪辑与字幕
- 适合：旅行航拍混剪、汽车与极限运动卡点片、品牌情绪大片与节奏感转场
- 技术（已验证）：NumPy · Skia · ffmpeg
- 样片代码：[samples/T-025/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-025)
- 技术（建议）：NumPy · Skia · ffmpeg
- 参考：[NASA ISS 地球轨道实拍影像](https://eol.jsc.nasa.gov/)

<a id="T-026"></a>

## T-026 视觉调查

![视觉调查](../images/T-026.jpg)

```text
用「视觉调查」：搭建冷峻炭黑多源取证桌面（#0B0C0E），用同一工程时间轴串联真实实拍航拍录像（平陆运河马道枢纽 5000 吨实船过闸）、干地开挖与通水起点照片、以及 134.2 km 全线三级船闸落差 CSV 数据；所有真实影像统一冷峻灰阶微颗粒质感，唯一信号红（#FF4A2E）负责白闪定格圆环与 ×2 像素放大镜、水位剖面红游标、纸面摘录卡正片叠底荧光红划线与跨框虚线指引，从实拍冷开场倒带切入多源同步网格与省水船闸示意，最后汇入证据总览图并配 Kokoro 沉稳旁白与出处。
```

- 内容类型：纪录片和纪实
- 素材：录像 · 照片 · 数据
- 技术类型：批注与前后对比 · 数据可视化 · 文稿转片
- 适合：深度调查报道、航天与工业复盘、科学争议核查与多信源纪实片
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-026/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-026)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/visual-investigation/STYLE.md)

<a id="T-027"></a>

## T-027 立体地图解说

![立体地图解说](../images/T-027.jpg)

```text
用「立体地图解说」：在 Three.js 里用真实高程瓦片网格（AWS SRTM）抬起 3D 起伏地形，辅以自然海岸线与按深浅分级的海水着色及暖低角太阳光影；镜头从外太空 3D 地球无缝俯冲进实拍卫星参考区，沿暗边琥珀发光运河路线低空掠过，再倾斜推入剖面展示船闸水位水阶与拔地而起的 3D 数据标柱，屏幕 2D 层通过精确世界坐标投影叠加中文地标引线、纵剖面水阶图与解说旁白。
```

- 内容类型：新闻资讯解说
- 素材：照片 · 数据
- 技术类型：数据可视化 · 分层视差与投影
- 适合：地理与工程巨构解说、航道与地缘新闻、国家公园与山地地形科普
- 技术（已验证）：WebGL · Three.js · Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-027/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-027)
- 技术（建议）：WebGL · Three.js · Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/map-explainer/STYLE.md)

<a id="T-028"></a>

## T-028 字幕新闻

![字幕新闻](../images/T-028.jpg)

```text
用「字幕新闻」：以静音可读的社交信息流新闻为准绳，第 4 帧即在公共领域实拍影像上砸出亮黄（#FFC21A）巨型钩子数字；画面按块级砸入带亮黄底块关键词高亮的特大无衬线中文大字与单行英文辅助，顺次串起自上而下压暗的占比扫描（仅留极窄亮条）、红双线账本对比分屏赛跑计数器、种群折线图、报告正片叠底荧光划线与轮廓蒙版切回实拍录像，兼顾横竖两版与快节奏旁白。
```

- 内容类型：新闻资讯解说
- 素材：录像 · 照片 · 数据
- 技术类型：剪辑与字幕 · 数据可视化 · 批注与前后对比
- 适合：社交媒体热点快讯、数据反转式新闻短视频、报告拆解与信息流传播
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-028/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-028)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[Lemo 说明](https://github.com/lemomo-ai/lemo-opuscar/blob/main/styles/caption-news/STYLE.md)

<a id="T-029"></a>

## T-029 企业经营汇报

![企业经营汇报](../images/T-029.jpg)

```text
用「企业经营汇报」：采用 Bloomberg/发布会级深色毛玻璃与 CSS 3D 连续镜头调度，由模拟季度经营 CSV 驱动 4 幕平滑转场——巨型琥珀金营收数字钩子配左色条 KPI 玻璃卡、SVG 渐变季度柱状图与项目进度甘特双盘、3D 推近聚焦 Q3 毛利悬崖红框预警、下季三阶行动路线卡；配青水沉稳高管公开音色与广播级字幕。
```

- 内容类型：年度回顾和数据总结
- 素材：数据
- 技术类型：数据可视化 · 文稿转片
- 适合：企业季度/年度经营总结、业务复盘简报、管理层汇报开场
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-029/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-029)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-030"></a>

## T-030 代码运行与调试讲解

![代码运行与调试讲解](../images/T-030.jpg)

```text
用「代码运行与调试讲解」：采用大字号多色语法高亮 VS Code 窗口与真实实跑终端分屏（不伪造输出），通过 CSS 3D 倾斜入场推正聚焦核心函数；触发真实 Python 除零异常后相机 1.24 倍推近第 4 行并点亮红波浪下划线与诊断气泡，随后平滑展开内联 Git Diff 绿色补丁并复跑展示 4/4 全绿通过徽标。
```

- 内容类型：教程和录屏演示
- 素材：数据
- 技术类型：批注与前后对比 · 文稿转片
- 适合：编程课程讲解、Bug 复盘教学、开源项目 PR/修复演示
- 技术（已验证）：HTML/CSS · Playwright · ffmpeg
- 样片代码：[samples/T-030/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-030)
- 技术（建议）：HTML/CSS · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-031"></a>

## T-031 软件功能发布录屏

![软件功能发布录屏](../images/T-031.jpg)

```text
用「软件功能发布录屏」：以 Apple/Linear 发布会级渐变大字开场，3D 透视俯仰飞入 Playwright 真实录制的高颜值 SaaS 演示工作台（含侧栏、火花折线卡与流光主按钮）；逐帧确定性播放录屏并随真实点击平滑推近 1.7 倍叠加矢量光标与双环涟漪，收尾退后虚化浮现双栏实测结果与明确能力边界。
```

- 内容类型：教程和录屏演示
- 素材：录屏 · 数据
- 技术类型：录屏增强 · 剪辑与字幕
- 适合：SaaS 新版本发布、工具软件实操宣讲、功能边界透明说明
- 技术（已验证）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-031/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-031)
- 技术（建议）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-032"></a>

## T-032 多图表数据更新复验

![多图表数据更新复验](../images/T-032.jpg)

```text
用「多图表数据更新复验」：采用《经济学人/NYT》暖纸面编辑部红线报头美学，宽裕呈现区域排名竞速柱、季度 SVG 趋势面积图与占比圆环；中段主图表优雅让位，右侧滑出印刷账本风源 CSV 审计抽屉并用荧光黄笔划亮华东 Q3 单格，单格从 320 修订至 465 瞬间驱动四图实时重算与华东物理超车登顶。
```

- 内容类型：年度回顾和数据总结
- 素材：数据
- 技术类型：数据可视化 · 批注与前后对比
- 适合：数据新闻与业务分析、多图表口径说明、数据变更可复现演示
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-032/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-032)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-033"></a>

## T-033 实物使用与对比测评

![实物使用与对比测评](../images/T-033.jpg)

```text
用「实物使用与对比测评」：以暗铝质感双机展台对峙开场，导入两款授权无标实物多视角图（轻薄笔记本与平板手写笔），通过 CSS 3D 镜头推拉依次呈现双机 3/4 视角展台、侧面激光卡尺实测厚度对照与微距工艺特写、CSV 驱动的五维客观参数对比表与胜出标记，收尾给出双栏适用人群与产品局限声明。
```

- 内容类型：产品广告和带货
- 素材：照片 · 数据
- 技术类型：批注与前后对比 · 数据可视化
- 适合：数码与消费品横评、同条件实测对比、客观选购指南
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-033/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-033)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-034"></a>

## T-034 三维结构与机制讲解

![三维结构与机制讲解](../images/T-034.jpg)

```text
用「三维结构与机制讲解」：用 Blender Python 工程建模导出单缸往复柱塞泵多部件 glTF 网格并在 Three.js 影棚光照下渲染；依次展示 CAD 灰模线框组装到金属 PBR 赋材、外壳平滑切开为半透明剖面与红边切口、真实曲柄连杆运动学驱动活塞与进排液单向阀球联动吸排流体粒子，屏幕 2D 层以世界坐标投影动态引线实时追踪关键零件。
```

- 内容类型：知识科普讲解
- 素材：三维模型 · 数据
- 技术类型：数据可视化 · 批注与前后对比
- 适合：机械与工业结构科普、产品内部原理拆解、工程教学演示
- 技术（已验证）：WebGL · Three.js · Blender · Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-034/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-034)
- 技术（建议）：WebGL · Three.js · Blender · Canvas 2D · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-035"></a>

## T-035 真人口播与知识图解

![真人口播与知识图解](../images/T-035.jpg)

```text
用「真人口播与知识图解」：面向知识口播账号，以公共领域专家出镜录像与醒目提问钩子开场；随后将口播画面优雅收束至侧栏/上栏，另一侧联动展开与讲稿同步的动态 SVG 知识图解 B-roll（火箭发射过载曲线、深空全向宇宙辐射屏蔽剖面），配静音可读大字关键词高亮字幕、实时声波条与收尾三点总结卡。
```

- 内容类型：口播 / 数字人
- 素材：录像 · 数据
- 技术类型：剪辑与字幕 · 批注与前后对比
- 适合：知识科普口播号、专家访谈可视化拆解、静音信息流教育短视频
- 技术（已验证）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-035/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-035)
- 技术（建议）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 参考：[NASA](https://images.nasa.gov/details/What%20Are%20the%20Dangers%20of%20Going%20to%20Space)

<a id="T-036"></a>

## T-036 个性化年度报告批量生成

![个性化年度报告批量生成](../images/T-036.jpg)

```text
用「个性化年度报告批量生成」：由同一套参数化视频模板驱动两组明确标明的匿名模拟个人年度行为数据（晨光读者 vs 代码夜行者），实时切换 52 周×7 天热力图格、核心指标卡、峰值月份与专属成就徽章，直观演示「1 套代码模板 → N 份差异化个人年报」的批量出片管线，并标注匿名脱敏与隐私不落库边界。
```

- 内容类型：年度回顾和数据总结
- 素材：数据
- 技术类型：数据可视化 · 批注与前后对比
- 适合：App 用户年度盘点批量出片、学习/运动个人成长回顾、团队成员个性化年终卡
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-036/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-036)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-037"></a>

## T-037 研究报告与制度文档转视频

![研究报告与制度文档转视频](../images/T-037.jpg)

```text
用「研究报告与制度文档转视频」：基于一份真实排版的多页开放研究简报（含逐页扫描图与页码坐标清单），在三维纸面运镜下先以荧光高亮描出第 1 页核心结论，再翻页聚焦第 2 页指标柱状图与引用依据；随后演示「原文表 3-1 指标修订（v1.0 → v1.1）」如何触发标注与结论卡片自动同步更新，并给出适用边界与局限声明。
```

- 内容类型：企业培训和课件
- 素材：照片 · 数据
- 技术类型：批注与前后对比 · 数据可视化
- 适合：企业研究报告速览、内部制度修订宣贯、政策白皮书与论文要点解读
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-037/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-037)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-038"></a>

## T-038 新闻更正与持续事件追踪

![新闻更正与持续事件追踪](../images/T-038.jpg)

```text
用「新闻更正与持续事件追踪」：围绕 NASA 公开可核验的旅行者一号遥测故障与修复事件，采用新闻编辑部更正卡片风格——先回放 v1 初报（2023-11-14 通信乱码），随即盖下红色「UPDATE · 事实更新」编审印章划掉过期判断，推入 2024-04-20 与 2024-06-13 两轮官方进展对照表、来源时间线与改片差异记录，完整示范负责任的持续追踪与更正流程。
```

- 内容类型：新闻资讯解说
- 素材：数据
- 技术类型：批注与前后对比 · 数据可视化
- 适合：科技与财经事件追踪、新闻核查与更正通报、版本演进时间线复盘
- 技术（已验证）：HTML/CSS · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-038/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-038)
- 技术（建议）：HTML/CSS · SVG · Playwright · ffmpeg
- 参考：[NASA JPL](https://www.jpl.nasa.gov/news/nasas-voyager-1-resumes-sending-engineering-updates-to-earth/)

<a id="T-039"></a>

## T-039 企业岗位 SOP 操作与纠错培训

![企业岗位 SOP 操作与纠错培训](../images/T-039.jpg)

```text
用「企业岗位 SOP 操作与纠错培训」：以真实可核验的「生产配置发布前四步灰度核查」为例，搭配 Playwright 真实录制的内部发布控制台操作画面与结构化步骤清单；先按步拆解拉取快照、Diff 校验、5% 灰度与回滚基线，随后以红绿双栏直观对照「跳过校验直接全量推送」的典型错误示范与标准合规动作，标注 SOP v2.4 可按配置一键重渲。
```

- 内容类型：企业培训和课件
- 素材：录屏 · 数据
- 技术类型：录屏增强 · 批注与前后对比
- 适合：企业新员工岗位培训、研发/运维标准操作流程（SOP）宣导、合规与纠错演练
- 技术（已验证）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-039/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-039)
- 技术（建议）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

<a id="T-040"></a>

## T-040 长访谈多主题切片短视频

![长访谈多主题切片短视频](../images/T-040.jpg)

```text
用「长访谈多主题切片短视频」：基于一段 54 秒公共领域宇航员访谈长素材及其逐词时间轴与人脸追踪轨迹，顶部全景波形条标出三段完整保留上下文的主题切片（历史跨度 / 时代转折 / 开放协作），下方同步播放对应实拍原声片段并配实时双语高亮字幕与上下文完整性徽标，直观呈现「一次转录、多条不失真拆条」的播客与访谈生产方法。
```

- 内容类型：播客和访谈可视化
- 素材：录像 · 数据
- 技术类型：高光切片 · 自动改画幅 · 剪辑与字幕
- 适合：播客与深度访谈矩阵拆条、创始人专访金句系列、发布会长录像多主题分发
- 技术（已验证）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 样片代码：[samples/T-040/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-040)
- 技术（建议）：HTML/CSS · Canvas 2D · SVG · Playwright · ffmpeg
- 参考：[NASA](https://images.nasa.gov/details/jsc2020m000133_Bob_Behnken_shares_thoughts_of_the_future_prior_to_SpaceX_Demo-2_mission)

<a id="T-041"></a>

## T-041 PPT/PDF 课程转视频

![PPT/PDF 课程转视频](../images/T-041.jpg)

```text
用「PPT/PDF 课程转视频」：以 50 页真实港交所上市公司业绩公告（腾讯控股 2026 Q3 业绩公布，0700.HK）为例，先由脚本提炼 5 页核心财务与运营单页并导出精确表格行与段落像素坐标；代码层开场将多页文档以扑克扇形动态展开并重组为三步精读课程大纲，随后在双栏教学舞台中随新闻主播中文旁白逐页翻动、平滑微距缩放聚焦关键财务行，以正片叠底荧光笔涂抹和错峰红框标签精准划出原文依据，另一侧同步驱动分部营收增速柱图、剔除新 AI 投入后的 Non-IFRS 利润还原桥（含 P.03 Hy4/WorkBuddy 生态实锤卡）与单季资本开支 5 倍飙升柱图，结尾汇总三步课程笔记与出处标注。
```

- 内容类型：企业培训和课件
- 素材：照片 · 数据
- 技术类型：文稿转片 · 批注与前后对比 · 数据可视化
- 适合：财报与研报 PDF 课程化精读、PPT 培训课件自动转讲解视频、长文档结构化拆解与企业内训
- 技术（已验证）：Canvas 2D · Playwright · ffmpeg
- 样片代码：[samples/T-041/](https://github.com/Chans-gh/AI-Coding-Video/tree/main/samples/T-041)
- 技术（建议）：Canvas 2D · Playwright · ffmpeg
- 参考：[AI Coding Video](https://github.com/Chans-gh/AI-Coding-Video)

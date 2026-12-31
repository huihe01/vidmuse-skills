# 动画与素材规范

## 可编辑场景

- 首页用完整 HTML。根元素声明 `data-composition-id`、`data-start="0"`、`data-duration`、`data-width`、`data-height` 和 `data-fps`。根时长决定导出范围，所有时间以秒计。画面在结束时刻前一帧完成落位。
- 多场景作品在 `compositions/` 下每个场景一个文件。首页挂载示例：

```html
<div id="intro" data-composition-id="intro"
  data-composition-src="compositions/intro.html"
  data-width="1920" data-height="1080" data-start="0"
  data-duration="3" data-track-index="1" data-track-kind="graphics"></div>
```

- 子场景的样式、标记和脚本都写在 `<template>` 内。内部根元素用 `id="root" data-composition-id="intro"`，定位填满父容器。宿主、场景标识和时间轴键保持一致。子元素 ID 加场景前缀。
- 决定出现时间的元素直接写入 HTML，使用稳定 id、`class="clip"`、`data-start`、`data-duration`。同一轨道放不重叠的片段，`data-track-index` 决定编辑器轨道，`z-index` 决定遮挡。字幕统一挂到 captions 轨道。仅对设计上有意的溢出、重叠声明布局豁免。
- 把可替换文案、品牌色和素材声明为首页 `data-composition-variables` 中的变量。文本和媒体可用 `data-var-text`、`data-var-src`，颜色用 CSS 自定义属性。脚本读 `window.__hyperframes.getVariables()`。服务会严格验证传入变量。

## 动画可重复定位

每个场景独立创建暂停的 GSAP 时间轴，构建完毕再注册：

```js
const tl = gsap.timeline({ paused: true });
tl.fromTo("#intro-title", { y: 32, opacity: 0 },
  { y: 0, opacity: 1, duration: 0.36, ease: "power3.out" }, 0.12);
window.__timelines = window.__timelines || {};
window.__timelines["intro"] = tl;
```

- 场景时间相对自身起点。不要把子时间轴再加入主时间轴。按绝对秒数排布动作。后续 fromTo 如果会覆盖前一段状态，用 immediateRender: false。
- 动画仅取决于当前时间。禁止依赖当前时钟、无种子的随机数、定时器、无限循环、运行时网络取数或上一帧状态。粒子先固定种子生成初始值，再从时间计算位置。Canvas、3D 和着色器要支持倒序定位，检查硬件不可用时的结果。
- 只给 clip 内层元素做显隐动画。不要修改 clip 本身的 display、visibility、autoAlpha。不要让 CSS 和 GSAP 同时控制同一 transform。优先动画 x、y、scale、rotation。文字逐字动画需处理中文标点和行宽，避免拆开组合字符。
- 转场让前后两段素材在切点附近短时重叠，检查切点前后有没有黑帧。花字保留主次层级，字幕按实际词级时间戳编排。图表保留真实数值与单位，不用库内自行播放的动画。透明贴纸去掉页面底色，用 WebM 或 MOV 导出，并在深浅两种底色上检查边缘。

## 媒体和组件

- 素材放在 `assets/`，引用不加前导斜线。非内置字体上传到 `assets/fonts/` 并声明 @font-face。优先使用用户素材，避免运行时依赖外部图像或字体。
- 直接在 video 标签上定时。保留原音用 `data-has-audio="true"`，否则 muted。独立 audio 必须有唯一 id。不要手动播放、暂停、跳转媒体，不设置 crossorigin。裁切用 data-media-start，变速用 data-playback-rate。
- Block 是自带时间轴的场景，通过 data-composition-src 挂载。Component 是代码片段，按注释整合 HTML、样式和动画。保留许可文件及前缀。不要假定组件目录中的所有文件都能单独渲染。
- 替换素材先检查长宽比和镜头时长。运行时调色、节拍分析、自动抠像目前没有对应的 VidMuse 特效接口。需要时明确说明限制。

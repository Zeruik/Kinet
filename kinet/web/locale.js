// Copy is kept alongside its translation to make future additions easy to audit.
const copy = {
  replay:["Replay","回放"], data:["Dataset","数据集"], learn:["Learning","学习"], deploy:["Deployment","部署"],
  offline:["Local only","仅本机"], open:["Open","打开"], export:["Export","导出"], close:["Close","关闭"],
  stop:["Stop session","结束会话"], stopped:["Session closed. You can close this tab.","会话已结束，可以关闭此标签页。"],
  stopHint:["This ends the local server for all tabs. Export any labels you want to keep before stopping.","本机服务和所有标签页的会话都将结束。请先导出需要保留的标注。"],
  detailsOf:["Sample details","采样详情"], axis:["Trace channel","波形通道"], metadata:["Channel","通道"],
  sourceClock:["Source clock","源时钟"], captureTime:["Corrected capture","校准采样时刻"], arrival:["Arrival","接收时刻"],
  clock:["Clock domain","时钟域"], age:["Age at tick","对齐时帧龄"], coordinates:["Coordinate frame","坐标系"],
  tick:["Aligned tick","对齐时刻"], noSample:["No usable sample at this tick.","此时刻没有可用的采样。"],
  about:["About & shortcuts","关于与快捷键"], motion:["Planar motion","平面运动"], capture:["Recording","录制"],
  synthetic:["Synthetic","合成数据"], imported:["Imported","已导入"], events:["events","条消息"], frames:["frames","帧"],
  prevSeq:["Previous sequence","上一序列"], nextSeq:["Next sequence","下一序列"], sequence:["Sequence","序列"],
  traj:["XY trajectory","XY 轨迹"], position:["Encoder","编码器"], centroid:["Vision","视觉"],
  speed:["Speed","速率"], noPosition:["No position samples","没有定位样本"], noVision:["No image available","暂无图像"],
  vision:["Vision","视觉"], sample:["Sample","采样"], streams:["Streams","数据流"], labels:["Labels","标注"],
  encoder:["Encoder","编码器"], imu:["IMU","惯性测量"], telemetry:["Telemetry","遥测"],
  togglePalette:["Switch grayscale / ice palette","切换灰度与冰蓝色板"],
  findLabels:["Search all labels","搜索所有标注"], importLabels:["Load labels","导入标注"], first:["First frame (Home)","第一帧 (Home)"],
  back:["Step back (←)","上一帧 (←)"], play:["Play (Space)","播放 (空格)"], pause:["Pause (Space)","暂停 (空格)"],
  ahead:["Step forward (→)","下一帧 (→)"], last:["Last frame (End)","最后一帧 (End)"], rate:["Playback rate","回放速度"],
  repeat:["Loop sequence","循环此序列"], addLabel:["Add label","添加标注"], seek:["Seek the timeline","拖动时间轴"],
  clean:["No quality flags","无质量标记"], visible:["Show or hide trace","显示或隐藏曲线"],
  noLabels:["No labels yet. Mark a point or an interval with L.","还没有标注。按 L 标记时间点或区间。"],
  noMatches:["No matches","没有匹配项"], edit:["Edit","编辑"], editLabel:["Edit label","编辑标注"], text:["Label text","标注内容"],
  start:["Start (s)","起始 (秒)"], end:["End (s)","结束 (秒)"], save:["Save","保存"], cancel:["Cancel","取消"],
  remove:["Delete","删除"], labelSaved:["Label saved in this session","标注已保存在本次会话中"],
  labelsLoaded:["Labels loaded","标注已载入"], labelDeleted:["Label removed","标注已删除"],
  loadLabels:["Replace current labels with the selected file?","用所选文件替换当前标注？"],
  replace:["Replace","替换"], unsaved:["Download your labels before replacing the recording. Session labels will be cleared.","更换录制前请先下载标注。切换后会清除当前会话的标注。"],
  labelHint:["Intervals include both endpoints. Export labels to keep them when you close the server.","区间包含两端。关闭服务前请导出标注以保留记录。"],
  load:["Open recording","打开录制"], choose:["Choose CSV or JSON","选择 CSV 或 JSON"],
  loadHint:["Kinet/1 format · 16 MiB maximum. Files stay on this computer.","Kinet/1 格式，最大 16 MiB。文件仅在本机处理。"],
  orNew:["Generate a simulation","生成仿真数据"], seed:["Seed","种子"], sequences:["Sequences","序列数"],
  duration:["Seconds each","每条秒数"], generate:["Generate","生成"], working:["Working locally…","本机处理中…"],
  training:["Training and checking the model…","正在训练并验证模型…"], recording:["Recording","原始录制"],
  model:["Ridge model","岭回归模型"], metrics:["Evaluation","评估结果"], bundle:["Software bundle","软件部署包"],
  exported:["Download requested","已请求下载"], fileLarge:["File is too large.","文件过大。"], invalidFile:["Select a compatible UTF-8 file.","请选择兼容的 UTF-8 文件。"],
  serverDown:["The local session is unavailable. Start Kinet and open its new link.","本机会话不可用。请启动 Kinet，打开新的会话链接。"],
  helpText:["Kinet captures, aligns and replays sensor streams locally. Its software predictor estimates 2D displacement. There is no hardware output.","Kinet 在本机记录、对齐和回放传感器数据流。软件预测器估计二维位移，没有控制硬件的输出。"],
  keys:["Space toggles playback. ← and → step one frame. Home and End seek. L adds a label. Click the map or drag the timeline to seek.","按空格切换播放，左右方向键逐帧移动，Home 和 End 跳到两端。按 L 标注，点击轨迹或拖动时间轴定位。"],
  privacy:["The session keeps data in memory. Export before stopping the terminal with Ctrl+C. Only share synthetic or authorized files.","数据暂存于内存。请先导出，再在终端按 Ctrl+C 结束服务。仅分享合成或获准的文件。"],
  version:["Version","版本"], footer:["Causal alignment · 20 Hz","因果对齐 · 20 Hz"], software:["Software only","仅软件仿真"],
  packets:["Events","消息"], length:["Duration","时长"], flagged:["Flagged frames","标记帧"], group:["Partition","分组"],
  train:["Train","训练"], test:["Held out","留出测试"], unassigned:["Unassigned","未分组"], time:["Time","时间"],
  split:["Whole-sequence split","按完整序列划分"], quality:["Quality log","质量记录"], allFlags:["All flags","所有标记"],
  filterSeq:["Find a sequence","查找序列"], flags:["Flags","标记"], sourceId:["Source SHA-256","来源 SHA-256"],
  eventCount:["Total events","消息总数"], frameCount:["Aligned frames","对齐帧数"], trainCount:["Train windows","训练窗口"],
  testCount:["Test windows","测试窗口"], excluded:["Excluded windows","排除窗口"], downloadData:["Export dataset","导出数据集"],
  openFrame:["Open frame","定位该帧"], none:["None","无"], clocks:["Clock calibration","时钟标定"], drift:["Drift","漂移"], device:["Device","设备"],
  trainTitle:["Predict 200 ms of motion","预测未来 200 毫秒的位移"], trainText:["Fit a ridge model to the difference between actual displacement and a constant-velocity forecast. Each example uses five causal frames from one sequence.","用岭回归拟合真实位移与恒速预测之间的差值。每个样本使用同一序列的五个因果对齐帧。"],
  trainNow:["Train & evaluate","训练并评估"], downloadModel:["Export model","导出模型"], downloadReport:["Export metrics","导出评估"],
  modelError:["Model RMSE","模型 RMSE"], baseError:["Baseline RMSE","基线 RMSE"], mae:["Model MAE","模型 MAE"],
  errors:["Displacement error","位移误差"], learned:["Temporal model","时序模型"], baseline:["Constant velocity","恒速基线"],
  details:["Held-out sequences","留出序列"], samples:["Windows","窗口数"], holdoutHint:["Scaling and fitting use the training sequences only. The chart shows Euclidean error on held-out windows. Lower is better.","仅使用训练序列拟合和标准化。图中显示留出窗口的欧氏距离误差，越低越好。"],
  toDeploy:["Try deployment","试用部署"], goTrain:["Open learning","前往学习"], runtime:["Offline inference","离线推理"],
  runtimeHint:["Use the model from this session or open a Kinet affine bundle. The forecast uses only the selected frame and its four predecessors.","使用本次训练的模型，或打开 Kinet 仿射部署包。预测仅使用所选帧及之前的四帧。"],
  selectBundle:["Open bundle","打开部署包"], downloadBundle:["Export bundle","导出部署包"], run:["Run inference","运行推理"],
  selected:["Active model","当前模型"], external:["Loaded bundle","外部部署包"], internal:["Session model","会话模型"], frame:["Frame index","帧索引"],
  move:["Next valid window","下个有效窗口"], result:["Predicted displacement","预测位移"], target:["Runtime","运行后端"],
  horizon:["Horizon","预测时长"], window:["Input","输入"], output:["Output","输出"], ready:["Ready","就绪"], noModel:["Train a model or open a bundle to continue.","请训练模型或导入部署包。"],
  noHardware:["No device connection. RK3588, K230 and ESP32 require separate validation.","未连接任何设备。RK3588、K230、ESP32 均需另行实机验证。"],
  badWindow:["No complete input window in this sequence.","此序列中没有完整输入窗口。"], useSession:["Use session model","使用会话模型"],
  recorded:["Recorded displacement","记录位移"], atTime:["At","时间点"], columns:["Sequence / time","序列与时间"],
  noInput:["Waiting for inference","等待推理"], perFrame:["per frame","每帧"], detailsHint:["Select a row to jump to replay.","点击行跳转至回放。"],
  missing:["Missing","缺失"], invalid:["Invalid","无效"], suspect:["Suspect","可疑"], late:["Late","迟到"], stale:["Stale","过期"], gap:["Gap","丢包"],
  trainHint:["Use at least two distinct sequences with complete encoder, IMU and vision windows.","至少需要两个不同的序列，包含完整的编码器、惯性测量和视觉窗口。"],
  staleLink:["Open Kinet from the link in its terminal.","请通过终端内的链接打开 Kinet。"],
  tooMany:["Showing the first 200 matches.","仅显示前 200 条匹配记录。"], fileError:["Could not load the file. Previous data was kept.","文件未能载入，已保留原有数据。"]
};
export let lang = navigator.language.toLowerCase().startsWith("zh") ? "zh" : "en";
export const t = key => copy[key]?.[lang === "zh" ? 1 : 0] ?? key;
export function translate(next = lang) {
  lang = next;
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  document.querySelectorAll("[data-t]").forEach(el => el.textContent = t(el.dataset.t));
  document.querySelectorAll("[data-ph]").forEach(el => el.placeholder = t(el.dataset.ph));
  document.querySelectorAll("[data-tip]").forEach(el => {
    el.title = t(el.dataset.tip);
    el.setAttribute("aria-label", el.title);
  });
  document.getElementById("lang").textContent = lang === "en" ? "中文" : "EN";
}

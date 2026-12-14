"""Build deterministic documentation diagrams using only the Python standard library."""
from pathlib import Path
from html import escape
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/assets'
B='#075397';O='#c96812';M='#637f96'
STYLE='text{font-family:Arial,"PingFang SC","Microsoft YaHei",sans-serif} .title{font-size:30px;font-weight:600;fill:#123f65}.label{font-size:20px;font-weight:600;fill:#194e78}.body{font-size:17px;fill:#637f96}.small{font-size:14px;fill:#637f96}'
def text(x,y,value,kind='body',anchor='start'):
 return f'<text x="{x}" y="{y}" class="{kind}" text-anchor="{anchor}">{escape(value)}</text>'
def box(x,y,w,h,title,lines=(),orange=False):
 fill='#fff3e6' if orange else '#f3f8fe'
 s=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="#d6e5f2"/>'+text(x+20,y+34,title,'label')
 return s+''.join(text(x+20,y+65+i*26,line) for i,line in enumerate(lines))
def arrow(x1,y1,x2,y2):return f'<path d="M{x1} {y1} L{x2} {y2}" fill="none" stroke="#c96812" stroke-width="2" marker-end="url(#arrow)"/>'
def save(name,title,h,body):
 OUT.mkdir(parents=True,exist_ok=True)
 s=f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{h}" viewBox="0 0 1200 {h}" role="img" aria-labelledby="title desc"><title id="title">{escape(title)}</title><desc id="desc">{escape(title)}。该图说明系统设计与执行范围，不展示训练指标。</desc><style>{STYLE}</style><defs><marker id="arrow" markerWidth="9" markerHeight="9" refX="8" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8" fill="#c96812"/></marker></defs><rect width="1200" height="{h}" rx="16" fill="white"/>'+text(36,52,title,'title')+body+'</svg>\n'
 (OUT/name).write_text(s)
b=''
for x,title,detail in [(36,'任务情境','为什么学'),(326,'能力情境','学什么'),(616,'资源情境','向谁学'),(906,'经验情境','怎么学')]:b+=box(x,88,258,98,title,[detail])
for i,(title,lines) in enumerate([('识别能力缺口',['目标与开发错误']),('检索与规划',['论文、方法与预算']),('执行与观测',['训练、资源与轨迹']),('验证与继承',['回归检查与独立测试'])]):
 x=36+i*290;b+=box(x,242,258,110,title,lines,orange=i==3)
 if i<3:b+=arrow(x+260,296,x+288,296)
b+=text(600,216,'研究目标：组织学习过程，逐步验证能力变化','body','middle')
b+='<path d="M1035 361 L1035 407 L165 407 L165 361" fill="none" stroke="#88a9c5" stroke-width="2" stroke-dasharray="6 6" marker-end="url(#arrow)"/>'+text(600,397,'开发反馈与实验经验回流；最终测试不参与下一轮决策','small','middle')
b+=text(36,451,'当前实现：有预算的小模型算术实验；并非无边界自主训练','small')
save('learning-loop.svg','科言星河：从任务目标到可验证的学习过程',480,b)
b=box(36,88,1128,92,'交互与知识入口',['DeepSeek Harness 对话 · 训练工作台 · 学术检索与论文阅读 Skill'])+arrow(600,184,600,211)
b+=box(36,218,1128,118,'平台自建控制层',['资源预检 / 任务队列 / 预算与取消 / 所属进程回收','关联阶段事件、数据版本、日志、模型产物与评测记录'])+arrow(600,340,600,367)
for i,(title,lines) in enumerate([('SFT',['veRL 原生训练器','自建 CLI 适配与导出']),('RL / OPD',['Torch / Transformers','单 NPU 轻量执行器']),('模型融合',['Torch / safetensors','CPU linear / SLERP']),('显式权重编辑',['Qwen3 受限 MLP 操作','独立审计与配对检查'])]):b+=box(36+i*290,374,258,130,title,lines,orange=i==3)
b+=box(36,532,1128,90,'共同观测与证据层',['真实曲线 / 推理采样 / NPU 观测 / 评测对照 / 候选谱系'])
b+=text(36,658,'算法与组件复用见 PROVENANCE；正式星河模型的多卡科学训练属于另一个项目范围','small')
save('system-architecture.svg','复用训练生态，构建统一的实验编排与验证平台',690,b)
b=''
for i,(title,lines) in enumerate([('规划与预检',['方法、资源和预算']),('执行与导出',['真实更新或权重操作']),('开发与回归评测',['总分与类别共同检查'])]):
 x=36+i*390;b+=box(x,98,348,112,title,lines)
 if i<2:b+=arrow(x+350,154,x+386,154)
b+=text(600,257,'开发表现改善，且已有能力不退化？','label','middle')
b+=arrow(600,274,300,316)+arrow(600,274,900,316)
b+=box(36,330,543,112,'通过：继承候选',['保存父模型与决策理由，进入下一轮'])+box(621,330,543,112,'未通过：保留已有最佳模型',['保留失败记录，按规则调整后续尝试'],True)
b+=box(36,476,1128,90,'结束后执行最终独立测试',['决定是否采纳；工作流 succeeded 不等于能力改善'],True)
b+=text(36,603,'停止与失败不会自动晋升；当前规则最多三轮，不自动修改训练源码','small')
save('validation-gates.svg','把任务完成、模型晋升与最终采用分开记录',635,b)
print('Built 3 documentation diagrams')

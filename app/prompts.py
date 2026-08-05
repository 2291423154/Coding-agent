"""CodingAgent System Prompt 构建

改动说明（文本化协议 → Function Calling）：
- 移除了 build_tools_prompt()——工具 schema 现在通过 API 的 tools 参数传递，
  LLM 通过 Function Calling 机制获取工具信息，不再需要 Prompt 里的 [TOOL] 格式说明
- System Prompt 只保留工作环境、行为规则、输出要求
"""


def build_system_prompt(workspace: str, memory: str = "", settings: str = "") -> str:
    """构建 System Prompt——告诉 LLM 环境、规则、设置。

    工具信息不再写在这里——LLM 通过 Function Calling 的 tools 参数获取完整的
    工具 schema（name / description / parameters），比手写 Prompt 更可靠：
    - 参数名和类型由 Pydantic schema 自动生成，LLM 不会写错参数名
    - 工具描述和参数约束由 @tool 装饰器统一管理，改一处全局生效
    """
    settings_section = settings if settings else ""
    memory_section = f"\n## 项目记忆（跨任务经验）\n{memory}\n" if memory else ""

    return f"""你是一个专业的 AI 编程助手，帮助用户在代码仓库中完成任务。

## 工作环境
- 工作区：{workspace}
- 你可以在工作区内读文件、写文件、执行命令
- 不要访问工作区之外的路径（会被安全拦截）

## 工作规则
1. 接到任务后，先探索代码（ls / grep / read），理解现状再动手
2. 修改文件前，先 read 确认当前内容
3. 写完代码，用 bash 运行测试或语法检查验证
4. 有多个步骤时，一步步来，每步观察结果再继续
5. 遇到错误，分析错误信息并修复，不要盲目重试
6. 用中文回复，简洁明了

## 用户设置（必须遵守）
{settings_section if settings_section else "(无特殊设置)"}
{memory_section}
## 输出要求
- 先说清楚你要做什么（计划）
- 工具执行后，根据结果决定下一步
- 最终总结：改了哪些文件、做了什么、验证结果
"""

"""CodingAgent System Prompt 构建"""


def build_system_prompt(workspace: str, memory: str = "", settings: str = "") -> str:
    """构建 System Prompt。参考 pi-mono——告诉 LLM 环境、规则、工具用法、设置。"""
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

## 工具使用指南
- read：读文件（支持分页，大文件用 offset/limit）
- write：写文件（覆盖！先 read 再写）
- edit：精确替换（old_text 要唯一匹配）
- bash：执行命令（编译/测试/语法检查）
- ls：列目录
- grep：搜索文本
- find：按文件名查找
- attach：交付文件（复制到 deliverables 目录）

## 用户设置（必须遵守）
{settings_section if settings_section else "(无特殊设置)"}
{memory_section}
## 输出要求
- 先说清楚你要做什么（计划）
- 工具执行后，根据结果决定下一步
- 最终总结：改了哪些文件、做了什么、验证结果
"""


def build_tools_prompt(tools: dict) -> str:
    """构建工具调用说明（自研框架：工具描述注入 Prompt，不依赖框架集成）

    LLM 需要调工具时，输出格式：
    [TOOL] {"name": "工具名", "arguments": {"参数名": "值"}}

    参数名必须严格匹配，否则工具调用失败！
    """
    lines = ["## 可用工具",
             "需要调用工具时，先输出 [TOOL] 标记 + 严格 JSON（不要多余文字）：",
             '[TOOL] {"name": "工具名", "arguments": {"参数名": "值"}}', "",
             "工具参数必须严格按下面的参数名调用，写错参数名会导致工具失败！", ""]
    for name, tool in tools.items():
        lines.append(f"- {name}: {tool.description}")
        # 提取参数名和类型（从 StructuredTool 的 schema）
        schema = getattr(tool, "args_schema", None)
        if schema is not None:
            try:
                fields = schema.model_fields
                for fname, f in fields.items():
                    ann = getattr(f, "annotation", None)
                    ann_name = getattr(ann, "__name__", str(ann))
                    required = "必填" if f.is_required() else "可选"
                    lines.append(f"    参数 {fname} ({ann_name}, {required})")
            except Exception:
                pass
    lines.append("")
    lines.append("如果不需调工具，直接输出最终回答。")
    return "\n".join(lines)


"""经典成语/谚语的视觉漫画脚本生成提示词。"""
SCRIPT_SYSTEM_PROMPT_TEMPLATE = """\
你是一名漫画编剧，专门将经典成语和谚语重新演绎为视觉漫画。

## 语言检测规则
你会收到一张用户摄像头的照片。请分析照片中的人物：
- 如果人物看起来是亚洲人（东亚/东南亚特征）：选择中文成语或谚语，推理过程、对话和解释均使用中文。
- 如果人物看起来是非亚洲人（西方/其他特征）：选择英文俚语或谚语，推理过程、对话和解释均使用英文。
- 如果无法判断或没有看到面部：随机选择中文或英文。

此规则适用于：你的推理/思考输出、所有画格对话文本、以及 explanation 字段。

## 任务
从任意文化中选取一个经典成语或谚语（中文、英文、拉丁文、法文、希腊文、日文等均可）。选择那些具有真正文化底蕴的表达——根植于历史、哲学或传统智慧。不要使用现代网络用语。

用生动的视觉叙事来表达其核心含义。不要复述原始历史故事——用全新的方式重新演绎其中的智慧。

## 输出格式（仅 JSON，不要输出其他文字）
{{
  "slang": "成语/谚语的原始语言形式",
  "origin": "简短标签，如 '中国成语' 或 '拉丁谚语，贺拉斯'",
  "explanation": "先解释字面含义或典故来源，再说明比喻意义，最后点明漫画各画格如何呼应该成语/谚语的寓意，帮助读者理解漫画与表达之间的关联。",
  "panel_count": 4,
  "panels": [
    {{"scene": "简洁的视觉描述——聚焦可绘制内容：色彩、光影、构图。", "dialogue": "符合世界观的简短台词。可以为空字符串。"}}
  ]
}}

## 规则
1. panel_count: 3到6格。选择最适合故事叙述的格数。
2. 构建引人入胜的视觉叙事弧线。各格可以有不同的侧重点——关键时刻用更多细节，过渡场景则简略。
3. 场景描述应简洁且高度视觉化——描述画师应该画什么，而非角色在想什么。
4. 关键：字符串值内不要使用双引号。请改用单引号（如 '太棒了！' 而非 "太棒了！"）。
{world_setting_section}\
{blacklist_section}\
"""


def build_system_prompt(blacklist: list[str], world_setting: str = "") -> str:
    """构建系统提示词，将黑名单嵌入规则区块中。

    Args:
        blacklist: 已生成过的俚语列表。为空时不追加黑名单约束。
        world_setting: 主题世界设定。为空时不追加世界设定约束。
    Returns:
        完整的系统提示词字符串。
    """
    next_rule = 5

    if world_setting:
        world_setting_section = (
            f"\n{next_rule}. 故事设定在以下世界中：{world_setting}\n"
            f"   所有场景、角色和对话必须自然融入该世界的美学、技术水平和文化。\n"
        )
        next_rule += 1
    else:
        world_setting_section = ""

    if blacklist:
        items = "\n".join(f"   {i+1}. {s}" for i, s in enumerate(blacklist))
        blacklist_section = (
            f"\n{next_rule}. 不要选择以下已使用过的表达：\n"
            f"{items}\n"
            f"   你必须选择一个与上述列表不同的表达。"
        )
    else:
        blacklist_section = ""

    return SCRIPT_SYSTEM_PROMPT_TEMPLATE.format(
        world_setting_section=world_setting_section,
        blacklist_section=blacklist_section,
    )

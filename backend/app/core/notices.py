"""合规与数据口径提示文案（后端为唯一来源，前端从 /api/meta/filters 读取）。"""

SORT_NOTICE = "按业绩比较基准中值排序，非实际收益，不代表未来表现"
BENCHMARK_NOTICE = "业绩比较基准不是预期收益率，不构成收益承诺"
SOURCE_NOTICE = (
    "数据来源：中国理财网信息披露平台公开披露页面，仅用于本地个人研究，不对外提供数据服务"
)
UNDISCLOSED_TEXT = "未披露"
SOURCE_BASE = "https://xinxipilu.chinawealth.com.cn/"
TIMEZONE_NOTE = "时间均为服务器本地时间（Asia/Shanghai）"

# 详情页构造函数
DETAIL_URL_TEMPLATE = (
    "https://xinxipilu.chinawealth.com.cn/queryMenu/prodType/prodTypeDetail?prodRegCode={prod_reg_code}"
)
# 列表页构造函数（cpmc/cpdjbm 留空，按发行机构 fxJG 过滤）
LIST_URL_TEMPLATE = (
    "https://xinxipilu.chinawealth.com.cn/queryMenu/prodType?cpmc=&fxjg={issuer}&cpdjbm="
)
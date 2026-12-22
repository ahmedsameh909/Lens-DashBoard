"""Small offline nearest-example classifier. Only returns editable chart definitions."""
import math
import re
from collections import Counter
from functools import lru_cache

from odoo import _

from odoo.exceptions import ValidationError

from .catalog import presets

EXAMPLES = {
    "profit": "profit|profits|profit and loss|net income|p&l|ارباح|الربح|المكسب|مكسب|ربح وخساره|الارباح والخسائر",
    "income": "income|revenue|revenues|الايرادات|ايراد|الدخل",
    "expense_mix": "expenses|costs|spending|المصاريف|مصروفات|مصروف|تكاليف|النفقات",
    "cashflow": "cash flow|cashflow|cash movement|التدفقات النقدية|تدفق نقدي|حركة الكاش|حركه النقديه",
    "cash": "cash balance|bank balance|savings|رصيد البنك|ارصده البنوك|المدخرات|رصيد الخزنة",
    "payable": "payables|vendor balances|vendor dues|مستحقات الموردين|ديون الموردين|الدائنين",
    "receivable": "receivables|customer balances|customer dues|مديونيه العملاء|مستحقات العملاء|المدينين",
    "sales_trend": "sales|sales trend|مبيعات|البيع|مبيعاتنا",
    "products": "top products|sales by product|best sellers|اكثر المنتجات مبيعا|المبيعات حسب المنتج|افضل المنتجات",
    "customers": "top customers|sales by customer|افضل العملاء|مبيعات العملاء|المبيعات حسب العميل",
    "orders": "orders|sales orders|طلبات البيع|اوامر البيع|الطلبات|الاوردرات",
    "purchases": "purchases|purchasing|vendor spend|المشتريات|مشتريات الموردين|الشراء",
    "contacts": "contacts|partners by country|جهات الاتصال|العملاء حسب البلد",
    "inventory": "inventory|stock levels|stock|المخزون|الكميات المتاحه",
    "stores": "store sales|sales by store|مبيعات الفروع|المبيعات حسب الفرع",
}
TRANSLATE = str.maketrans("أإآةى٠١٢٣٤٥٦٧٨٩", "اااهي0123456789")


def _clean(text):
    text = re.sub(r"[\u064b-\u065fـ]", "", text.lower().translate(TRANSLATE))
    return " ".join(re.sub(r"\bال(?=\w{3,})", "", text).split())


def _features(text):
    terms = Counter()
    for word in re.findall(r"\w+", text):
        padded = "^" + word + "$"
        terms.update(padded[i:i+3] for i in range(len(word)))
        terms["=" + word] += 2
    return terms


def _vector(terms, weights):
    vector = {k: v * weights[k] for k, v in terms.items() if k in weights}
    norm = math.sqrt(sum(x*x for x in vector.values())) or 1
    return {k: v / norm for k, v in vector.items()}


@lru_cache(maxsize=1)
def _index():
    samples = [(key, _features(_clean(example))) for key, group in EXAMPLES.items()
               for example in group.split("|")]
    counts = Counter(k for _, terms in samples for k in terms)
    weights = {k: 1 + math.log(len(samples) / n) for k, n in counts.items()}
    return weights, [(key, _vector(terms, weights)) for key, terms in samples]


def suggest(env, prompt):
    text = _clean(prompt)
    weights, samples = _index()
    query = _vector(_features(text), weights)
    score, key = max((sum(query.get(k, 0) * v for k, v in vec.items()), name)
                     for name, vec in samples)
    if score < 0.47:
        raise ValidationError(_("Try a measure such as sales, profit, expenses or stock."))
    chart = presets(env)[key]
    match = re.search(r"\b(\d+)\s*(?:months?|شهور|اشهر|شهر)", text)
    if match:
        months = int(match[1])
        if months not in (1, 3, 6, 12):
            raise ValidationError(_("Choose 1, 3, 6 or 12 months, or use the dashboard date picker."))
        chart["period"] = "month" if months == 1 else f"{months}m"
    else:
        for pattern, period in [(r"today|\bيوم\b|نهارده", "today"), (r"this week|اسبوع ده|هذا اسبوع", "week"),
                                (r"this month|شهر ده|هذا شهر|شهر حالي", "month"),
                                (r"this year|سنه دي|هذا عام|سنه حاليه", "year"),
                                (r"all time|كل فترات", "all")]:
            if re.search(pattern, text):
                chart["period"] = period
                break
    if (chart["date"] and chart["measure"] not in ("@payable", "@receivable", "@cash")
            and (match or re.search(r"monthly|daily|weekly|شهري|يومي|اسبوعي|حسب شهر|trend", text))):
        if key not in ("customers", "products", "stores") and "حسب حساب" not in text:
            chart.update(kind="line", group=chart["date"])
            if re.search(r"daily|يومي", text):
                chart["interval"] = "day"
            elif re.search(r"weekly|اسبوعي", text):
                chart["interval"] = "week"
    if chart["model"] in ("sale.report", "sale.order", "account.move.line", "purchase.report"):
        if re.search(r"by (customer|vendor|partner)|حسب (عميل|مورد|شريك)", text):
            chart.update(group="partner_id", kind="horizontal")
        elif re.search(r"by product|حسب (منتج|صنف)", text):
            if chart["model"] != "sale.order":
                chart.update(group="product_id", kind="bar")
    for pattern, kind in [(r"\bkpi\b|بطاقه|رقم واحد", "kpi"), (r"table|جدول", "table"),
                          (r"pie|دائري", "pie"), (r"bar|اعمده", "bar"), (r"line|خطي", "line")]:
        if re.search(pattern, text):
            chart["kind"] = kind
            break
    if chart["kind"] != "kpi" and not chart["group"]:
        chart["group"] = chart["date"]
    chart.update(height=1 if chart["kind"] == "kpi" else 2,
                 width=4 if chart["kind"] == "kpi" else 6, title=prompt.strip()[:120])
    return chart

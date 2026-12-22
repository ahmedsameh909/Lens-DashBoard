# Lens Dashboards for Odoo 18.0

اختر حقل الصف وحقل العمود لرسم المبيعات حسب التاريخ أو العميل أو أي حقل متاح. تدعم اللوحات العربية والإنجليزية والمعاينة المباشرة وفتح السجلات من الرسم.

![رسم المبيعات حسب تاريخ الطلب باستخدام بيانات تجريبية](lens_dashboard/docs/editor-ar.png)

## تنزيل الإضافة

يحتاج Odoo 20 إلى PostgreSQL 16 أو أحدث. تم اختبار الإضافة على هذا الإصدار باستخدام PostgreSQL 18.

اختر الإصدار المطابق لنسخة Odoo عندك. الفرع الرئيسي `main` لإصدار 18.

| Odoo | الفرع | تحميل ZIP |
| --- | --- | --- |
| 17.0 | [17.0](https://github.com/ahmedsameh909/Lens-DashBoard/tree/17.0) | [Lens Dashboard 17.0](https://github.com/ahmedsameh909/Lens-DashBoard/archive/refs/heads/17.0.zip) |
| 18.0 | [18.0](https://github.com/ahmedsameh909/Lens-DashBoard/tree/18.0) | [Lens Dashboard 18.0](https://github.com/ahmedsameh909/Lens-DashBoard/archive/refs/heads/18.0.zip) |
| 19.0 | [19.0](https://github.com/ahmedsameh909/Lens-DashBoard/tree/19.0) | [Lens Dashboard 19.0](https://github.com/ahmedsameh909/Lens-DashBoard/archive/refs/heads/19.0.zip) |
| 20.0 | [20.0](https://github.com/ahmedsameh909/Lens-DashBoard/tree/20.0) | [Lens Dashboard 20.0](https://github.com/ahmedsameh909/Lens-DashBoard/archive/refs/heads/20.0.zip) |

فك الضغط وانقل مجلد `lens_dashboard` إلى مسار الإضافات. أعد تشغيل Odoo، حدّث قائمة التطبيقات ثم اختَر **Activate** أو **Upgrade**.

## رسم المبيعات حسب التاريخ

افتح **لوحات Lens ← لوحاتي ← إضافة رسم**، واختَر **أعمدة** من مصدر **أوامر البيع**. اجعل حقل الصف `date_order` وحقل العمود `amount_total`، ثم اختَر **الشهر** و**المجموع**. يعرض المثال الطلبات المؤكدة بعملة الشركة شاملًا الضريبة. استخدم `amount_untaxed` لعرض المبالغ قبل الضريبة.

[دليل الاستخدام والصلاحيات والاختبارات](lens_dashboard/README.md)

## Quick start

Install the `lens_dashboard` directory from the branch for your Odoo version. The module requires only `base` and `web`. With Sales installed, choose **Sales Orders → Row field → Order Date** and **Column field → Total**. Select **Month** and **Sum**, then save. Click a bar to inspect the orders behind it. Each dashboard belongs to one user and company.

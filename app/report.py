import os
import uuid
import threading
import time
from datetime import datetime, timedelta
from io import BytesIO

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

import numpy as np

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak
from reportlab.lib.units import cm

from app.config import (
    REPORT_DIR, SECRET_KEY,
    FUNNEL_STEP_NAMES, FUNNEL_STEPS
)
from app import storage
from app.funnel import calculate_funnel
from app.segment import segment_all, compare_dimensions
from app.impact import calculate_feature_importance, churn_vs_converted_profile
from app.cohort import cohort_analysis
from app.attribution import all_attribution_models

_chinese_font_available = False
_chinese_font_path = None


def _setup_chinese_font():
    global _chinese_font_available, _chinese_font_path
    try:
        font_names = [f.name for f in fm.fontManager.ttflist]
        chinese_fonts = ['SimHei', 'Microsoft YaHei', 'Noto Sans CJK SC', 'WenQuanYi Zen Hei', 'Arial Unicode MS']
        for f in chinese_fonts:
            if f in font_names:
                plt.rcParams['font.sans-serif'] = [f]
                plt.rcParams['axes.unicode_minus'] = False
                _chinese_font_available = True
                break
    except Exception:
        pass


_setup_chinese_font()


def _generate_funnel_chart(funnel_data):
    fig, ax = plt.subplots(figsize=(10, 6))

    steps = [f['step_name'] for f in funnel_data['funnel']]
    counts = [f['count'] for f in funnel_data['funnel']]

    y_pos = np.arange(len(steps))
    max_count = max(counts) if counts else 1

    bar_widths = [c / max_count * 0.8 for c in counts]
    left_offsets = [(1 - w) / 2 for w in bar_widths]

    for i, (w, left) in enumerate(zip(bar_widths, left_offsets)):
        ax.barh(i, w, left=left, height=0.6, color=f'C{i}', alpha=0.8)
        ax.text(0.5, i, f'{steps[i]}\n{counts[i]}人', ha='center', va='center', fontsize=11, fontweight='bold')

    for i in range(len(steps) - 1):
        rate = funnel_data['funnel'][i + 1]['conversion_rate']
        ax.annotate(f'{rate*100:.1f}%', xy=(0.5, i - 0.3), xytext=(0.5, i + 0.3),
                    ha='center', va='center', fontsize=10, color='red',
                    arrowprops=dict(arrowstyle='->', color='gray'))

    ax.set_xlim(0, 1)
    ax.set_ylim(-0.5, len(steps) - 0.5)
    ax.set_yticks([])
    ax.set_xticks([])
    ax.set_title('转化漏斗图', fontsize=14, fontweight='bold')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['bottom'].set_visible(False)
    ax.spines['left'].set_visible(False)

    plt.tight_layout()
    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return buf


def _generate_segment_chart(segment_data, dim_name):
    fig, ax = plt.subplots(figsize=(10, 6))

    segments = list(segment_data.keys())
    pay_rates = []
    for seg in segments:
        funnel = segment_data[seg]['funnel']
        pay_step = next((s for s in funnel if s['step'] == 'pay'), None)
        pay_rates.append(pay_step['overall_rate'] * 100 if pay_step else 0)

    sorted_pairs = sorted(zip(segments, pay_rates), key=lambda x: x[1], reverse=True)
    segments_sorted = [p[0] for p in sorted_pairs]
    rates_sorted = [p[1] for p in sorted_pairs]

    bars = ax.bar(segments_sorted, rates_sorted, color='steelblue', alpha=0.7)
    for bar, rate in zip(bars, rates_sorted):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
                f'{rate:.1f}%', ha='center', va='bottom', fontsize=9)

    ax.set_ylabel('付费转化率 (%)', fontsize=11)
    ax.set_title(f'按{dim_name}维度对比 - 付费转化率', fontsize=13, fontweight='bold')
    ax.set_ylim(0, max(rates_sorted) * 1.2 if rates_sorted else 10)
    plt.xticks(rotation=15)
    plt.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return buf


def _generate_cohort_chart(cohort_data):
    fig, ax = plt.subplots(figsize=(10, 6))

    matrix = cohort_data['retention_matrix']
    if not matrix:
        buf = BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    weeks = list(range(0, min(8, len([k for k in matrix[0] if k.startswith('week_')]))))

    for i, row in enumerate(matrix[:6]):
        rates = []
        for w in weeks:
            key = f'week_{w}'
            if key in row:
                rates.append(row[key]['retention_rate'] * 100)
            else:
                rates.append(None)
        ax.plot(weeks, rates, marker='o', label=row['cohort_week'], linewidth=1.5)

    ax.set_xlabel('周数', fontsize=11)
    ax.set_ylabel('留存率 (%)', fontsize=11)
    ax.set_title('队列留存曲线 (按注册周)', fontsize=13, fontweight='bold')
    ax.legend(loc='best', fontsize=8)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return buf


def _generate_importance_chart(importance_data):
    fig, ax = plt.subplots(figsize=(10, 6))

    features = [f['feature'] for f in importance_data['feature_importance']]
    importances = [f['importance_pct'] for f in importance_data['feature_importance']]

    y_pos = np.arange(len(features))
    bars = ax.barh(y_pos, importances, color='coral', alpha=0.7)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(features)
    ax.invert_yaxis()
    ax.set_xlabel('重要性 (%)', fontsize=11)
    ax.set_title('影响因子特征重要性 Top10', fontsize=13, fontweight='bold')

    for bar, imp in zip(bars, importances):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2,
                f'{imp:.1f}%', va='center', fontsize=9)

    plt.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return buf


def _generate_recommendations(funnel_data, importance_data):
    recommendations = []

    for i in range(len(funnel_data['funnel']) - 1):
        step = funnel_data['funnel'][i]
        next_step = funnel_data['funnel'][i + 1]
        rate = next_step['conversion_rate']

        if rate < 0.3:
            recommendations.append({
                'severity': 'high',
                'step': step['step_name'],
                'suggestion': f'{step["step_name"]} -> {next_step["step_name"]}转化率仅{rate*100:.1f}%，建议重点优化该环节，排查是否有流程障碍。'
            })
        elif rate < 0.5:
            recommendations.append({
                'severity': 'medium',
                'step': step['step_name'],
                'suggestion': f'{step["step_name"]} -> {next_step["step_name"]}转化率{rate*100:.1f}%，有提升空间，可考虑引导优化。'
            })

    top_features = importance_data.get('feature_importance', [])[:3]
    for feat in top_features:
        recommendations.append({
            'severity': 'info',
            'step': '影响因子',
            'suggestion': f'特征「{feat["feature"]}」重要性排名第{feat["rank"]}（{feat["importance_pct"]:.1f}%），建议关注该维度的用户运营。'
        })

    return recommendations


def generate_report(report_type='weekly', period='2024-W01'):
    task_id = uuid.uuid4().hex
    filename = f'report_{task_id}.pdf'
    filepath = os.path.join(REPORT_DIR, filename)

    task_data = {
        'task_id': task_id,
        'status': 'processing',
        'report_type': report_type,
        'period': period,
        'filename': filename,
        'created_at': datetime.now().isoformat(),
        'url': None,
        'error': None,
    }
    storage.add_report_task(task_id, task_data)

    thread = threading.Thread(target=_do_generate_report, args=(task_id, filepath, report_type, period))
    thread.daemon = True
    thread.start()

    return task_data


def _do_generate_report(task_id, filepath, report_type, period):
    try:
        funnel_data = calculate_funnel()
        segment_data = segment_all()
        importance_data = calculate_feature_importance(top_n=10)
        cohort_data = cohort_analysis(weeks=12)
        attribution_data = all_attribution_models()
        recommendations = _generate_recommendations(funnel_data, importance_data)

        doc = SimpleDocTemplate(
            filepath,
            pagesize=A4,
            rightMargin=2*cm,
            leftMargin=2*cm,
            topMargin=2*cm,
            bottomMargin=2*cm
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('CustomTitle', parent=styles['Title'], fontSize=18, spaceAfter=20)
        h2_style = ParagraphStyle('CustomH2', parent=styles['Heading2'], fontSize=14, spaceAfter=10, textColor=colors.darkblue)
        h3_style = ParagraphStyle('CustomH3', parent=styles['Heading3'], fontSize=12, spaceAfter=8)
        body_style = ParagraphStyle('CustomBody', parent=styles['BodyText'], fontSize=10, spaceAfter=6)

        story = []

        story.append(Paragraph(f'增长漏斗分析报告 ({period})', title_style))
        story.append(Paragraph(f'报告类型: {report_type} | 生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M")}', body_style))
        story.append(Spacer(1, 0.5*cm))

        story.append(Paragraph('一、整体漏斗概览', h2_style))

        funnel_chart_buf = _generate_funnel_chart(funnel_data)
        funnel_img = Image(funnel_chart_buf, width=16*cm, height=10*cm)
        story.append(funnel_img)
        story.append(Spacer(1, 0.3*cm))

        funnel_table_data = [['步骤', '人数', '转化率', '整体转化率', '流失人数', '流失率']]
        for step in funnel_data['funnel']:
            funnel_table_data.append([
                step['step_name'],
                f"{step['count']:,}",
                f"{step['conversion_rate']*100:.1f}%",
                f"{step['overall_rate']*100:.1f}%",
                f"{step['dropoff_count']:,}",
                f"{step['dropoff_rate']*100:.1f}%",
            ])

        funnel_table = Table(funnel_table_data, colWidths=[3*cm, 2.5*cm, 2.5*cm, 3*cm, 2.5*cm, 2.5*cm])
        funnel_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.darkblue),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.gray),
        ]))
        story.append(funnel_table)
        story.append(PageBreak())

        story.append(Paragraph('二、维度切分对比', h2_style))

        for dim, dim_name in [('channel', '渠道'), ('device', '设备'), ('user_type', '用户属性')]:
            story.append(Paragraph(f'{dim_name}维度对比', h3_style))
            if dim in segment_data and segment_data[dim]:
                seg_chart_buf = _generate_segment_chart(segment_data[dim], dim_name)
                seg_img = Image(seg_chart_buf, width=16*cm, height=9*cm)
                story.append(seg_img)
                story.append(Spacer(1, 0.2*cm))

        story.append(PageBreak())

        story.append(Paragraph('三、影响因子分析', h2_style))
        importance_chart_buf = _generate_importance_chart(importance_data)
        importance_img = Image(importance_chart_buf, width=16*cm, height=10*cm)
        story.append(importance_img)
        story.append(Spacer(1, 0.3*cm))

        imp_table_data = [['排名', '特征', '重要性', '占比']]
        for feat in importance_data['feature_importance'][:10]:
            imp_table_data.append([
                feat['rank'],
                feat['feature'],
                f"{feat['importance']:.4f}",
                f"{feat['importance_pct']:.1f}%",
            ])

        imp_table = Table(imp_table_data, colWidths=[2*cm, 4*cm, 3*cm, 3*cm])
        imp_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightcoral),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.gray),
        ]))
        story.append(imp_table)
        story.append(PageBreak())

        story.append(Paragraph('四、队列留存分析', h2_style))
        cohort_chart_buf = _generate_cohort_chart(cohort_data)
        cohort_img = Image(cohort_chart_buf, width=16*cm, height=10*cm)
        story.append(cohort_img)
        story.append(Spacer(1, 0.5*cm))

        story.append(Paragraph('五、优化建议措施', h2_style))
        for i, rec in enumerate(recommendations, 1):
            severity_icon = '[HIGH]' if rec['severity'] == 'high' else '[MED]' if rec['severity'] == 'medium' else '[INFO]'
            story.append(Paragraph(f'{i}. {severity_icon} {rec["suggestion"]}', body_style))
            story.append(Spacer(1, 0.15*cm))

        doc.build(story)

        url = f'/static/reports/{os.path.basename(filepath)}?token={_generate_token(task_id)}'

        storage.update_report_task(task_id, status='completed', url=url, completed_at=datetime.now().isoformat())

    except Exception as e:
        storage.update_report_task(task_id, status='failed', error=str(e))
        print(f"[Report] Generation failed: {e}")


def _generate_token(task_id):
    import hashlib
    ts = str(int(datetime.now().timestamp()))
    raw = f"{task_id}{SECRET_KEY}{ts}"
    token = hashlib.md5(raw.encode()).hexdigest()[:16] + '.' + ts
    return token


def verify_token(task_id, token):
    if not token or '.' not in token:
        return False
    token_hash, ts_str = token.split('.', 1)
    try:
        ts = int(ts_str)
    except ValueError:
        return False

    if datetime.now().timestamp() - ts > 24 * 3600:
        return False

    import hashlib
    raw = f"{task_id}{SECRET_KEY}{ts_str}"
    expected = hashlib.md5(raw.encode()).hexdigest()[:16]
    return token_hash == expected


def get_report_task(task_id):
    task = storage.get_report_task(task_id)
    if not task:
        return None
    return task

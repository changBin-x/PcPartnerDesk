/**
 * @file calendar_preview.c
 * @brief 将标准输入中的公历日期交给 ET700 现有历法引擎，只读输出制表符分隔的字段。
 */
#include <stdio.h>

#include "core/calendar_engine.h"

int main(void) {
  int year, month, day;
  while (scanf("%d-%d-%d", &year, &month, &day) == 3) {
    UpCalendarDay d;
    if (calendar_get_day_info(year, month, day, &d) != 0) return 1;
    printf("%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%d\t",
           d.year_ganzhi, d.zodiac, d.lunar_month_name, d.lunar_day_name,
           d.month_ganzhi, d.day_ganzhi, d.yi_text, d.ji_text, d.nayin,
           d.chongsha, d.pengzu, d.next_term_name, d.next_term_days);
    for (int i = 0; i < 12; ++i) putchar(d.shichen_ji[i] ? '1' : '0');
    putchar('\n');
  }
  return ferror(stdin) || ferror(stdout);
}

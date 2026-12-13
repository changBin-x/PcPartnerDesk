/** @file moon_data.c 从 ET700 月相实现导出北京时间的逐分钟样本。 */
#include <stdio.h>
#include <stdlib.h>

#include "core/moon_phase.h"

int main(int argc, char** argv) {
  if (argc != 4) return 1;
  FILE* file = fopen(argv[1], "wb");
  if (!file) return 1;
  const int64_t end = strtoll(argv[3], NULL, 10);
  for (int64_t t = strtoll(argv[2], NULL, 10); t < end; t += 60) {
    UpMoon m = moon_at(t);
    /* 低 10 位存千分数，随后一位表示亏月，高三位为月相序号。 */
    int bits = m.lit | (m.waning << 10) | (m.phase << 11);
    if (fputc(bits & 255, file) == EOF || fputc(bits >> 8, file) == EOF) {
      fclose(file);
      return 1;
    }
  }
  return fclose(file) != 0;
}

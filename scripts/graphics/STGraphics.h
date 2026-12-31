#pragma once
#include <stdint.h>
#include <stddef.h>
#include <cairo.h>

// Keep Pango ownership in this library. A run stays valid for its layout's lifetime.
typedef struct STLayout STLayout;
typedef struct {
    int start, length, count, rtl;
    double x, width;
    const char *family;
} STRunInfo;
typedef struct {
    unsigned id;
    int byteIndex;
    double x, y, advance;
} STGlyph;
typedef struct {
    double width, ascent, descent;
    int runs, lineBytes;
} STLineInfo;
int st_font_register(const char *file, char *family, int capacity);
STLayout *st_text_create(const char *utf8, int length);
void st_text_release(STLayout *);
void st_text_style(STLayout *, int start, int end, const char *family, double size,
                   int weight, int italic, double kern, double baseline, double width, const char *features);
STLineInfo st_text_shape(STLayout *, double wrapWidth);
STRunInfo st_text_run(STLayout *, int index);
void st_text_glyphs(STLayout *, int run, STGlyph *result);
void st_text_paint(STLayout *, int run, int start, int count, cairo_t *cr, int path);
double st_text_cursor(STLayout *, int byteIndex, double *other);
int st_text_index(STLayout *, double x);
int st_bitmap_png(cairo_surface_t *surface, unsigned char **bytes, unsigned long *length);
void st_bitmap_free(void *bytes);
cairo_surface_t *st_load_png(const unsigned char *data, size_t count);
cairo_surface_t *st_bitmap_create(int width, int height);
void st_bitmap_export(cairo_surface_t *surface, unsigned char *dest, int stride, int format);
void st_bitmap_import(cairo_surface_t *surface, const unsigned char *src, int stride, int format);

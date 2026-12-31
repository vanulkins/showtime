#include "STGraphics.h"
#include <fontconfig/fontconfig.h>
#include <pango/pangocairo.h>
#include <pango/pangofc-fontmap.h>
#include <math.h>
#include <string.h>

typedef struct {
    PangoGlyphItem *item;
    char *family;
    double x;
} Run;

struct STLayout {
    PangoLayout *layout;
    PangoAttrList *styles;
    int count, styleCount;
    Run *runs;
};

static int units(double n) {
    return (int)round(CLAMP(n, -1000000.0, 1000000.0) * PANGO_SCALE);
}
static double points(int n) { return (double)n / PANGO_SCALE; }

int st_font_register(const char *file, char *family, int capacity) {
    if (!file || !family || capacity <= 0) return 0;
    FcConfig *config = FcConfigGetCurrent();
    int faces;
    FcPattern *font = FcFreeTypeQuery((const FcChar8 *)file, 0, NULL, &faces);
    if (!font) return 0;
    FcChar8 *name = NULL;
    int ok = FcPatternGetString(font, FC_FAMILY, 0, &name) == FcResultMatch &&
             FcConfigAppFontAddFile(config, (const FcChar8 *)file);
    if (ok) {
        g_strlcpy(family, (const char *)name, capacity);
        pango_fc_font_map_config_changed(PANGO_FC_FONT_MAP(pango_cairo_font_map_get_default()));
    }
    FcPatternDestroy(font);
    return ok;
}

STLayout *st_text_create(const char *utf8, int length) {
    STLayout *s = g_new0(STLayout, 1);
    PangoContext *context = pango_font_map_create_context(pango_cairo_font_map_get_default());
    pango_context_set_round_glyph_positions(context, FALSE);
    cairo_font_options_t *opts = cairo_font_options_create();
    cairo_font_options_set_hint_style(opts, CAIRO_HINT_STYLE_NONE);
    cairo_font_options_set_hint_metrics(opts, CAIRO_HINT_METRICS_OFF);
    pango_cairo_context_set_font_options(context, opts);
    cairo_font_options_destroy(opts);
    s->layout = pango_layout_new(context);
    g_object_unref(context);
    pango_layout_set_text(s->layout, utf8, length);
    s->styles = pango_attr_list_new();
    return s;
}

void st_text_release(STLayout *s) {
    if (!s) return;
    for (int i = 0; i < s->count; i++) g_free(s->runs[i].family);
    g_free(s->runs);
    g_object_unref(s->layout);
    pango_attr_list_unref(s->styles);
    g_free(s);
}

static void style(STLayout *s, PangoAttribute *a, int start, int end) {
    a->start_index = start;
    a->end_index = end;
    pango_attr_list_insert(s->styles, a);
}

void st_text_style(STLayout *s, int start, int end, const char *family, double size,
                   int weight, int italic, double kern, double baseline, double width, const char *features) {
    PangoFontDescription *font = pango_font_description_new();
    pango_font_description_set_family(font, family);
    pango_font_description_set_absolute_size(font, units(size));
    pango_font_description_set_weight(font, (PangoWeight)weight);
    pango_font_description_set_style(font, italic ? PANGO_STYLE_ITALIC : PANGO_STYLE_NORMAL);
    if (width != 0) {
        int stretch = PANGO_STRETCH_NORMAL + (int)round(CLAMP(width, -1.0, 1.0) * 4);
        pango_font_description_set_stretch(font, (PangoStretch)stretch);
        char axis[48];
        g_snprintf(axis, sizeof(axis), "wdth=%.2f", 100.0 + CLAMP(width,-1.0,1.0) * 50);
        pango_font_description_set_variations(font, axis);
    }
    style(s, pango_attr_font_desc_new(font), start, end);
    if (features && *features)
        style(s,pango_attr_font_features_new(features),start,end);
    pango_font_description_free(font);
    if (kern != 0) style(s, pango_attr_letter_spacing_new(units(kern)), start, end);
    if (baseline != 0) style(s, pango_attr_rise_new(units(baseline)), start, end);
    // Keep attribute boundaries even when the font does not change. Swift resolves the actual paint.
    style(s, pango_attr_foreground_new(++s->styleCount & 65535, 0, 0), start, end);
}

STLineInfo st_text_shape(STLayout *s, double wrapWidth) {
    PangoLayout *layout = s->layout;
    pango_layout_set_attributes(layout, s->styles);
    if (wrapWidth >= 0) {
        pango_layout_set_width(layout, units(wrapWidth));
        pango_layout_set_wrap(layout, PANGO_WRAP_WORD_CHAR);
        pango_layout_set_ellipsize(layout, PANGO_ELLIPSIZE_NONE);
    } else {
        pango_layout_set_single_paragraph_mode(layout, TRUE);
    }
    PangoLayoutLine *line = pango_layout_get_line_readonly(layout, 0);
    PangoRectangle logical;
    pango_layout_line_get_extents(line, NULL, &logical);
    int lineBytes = line->length;
    if (pango_layout_get_line_count(layout) > 1)
        lineBytes = pango_layout_get_line_readonly(layout, 1)->start_index;
    s->count = g_slist_length(line->runs);
    s->runs = g_new0(Run, s->count);
    double x = 0;
    int i = 0;
    for (GSList *link = line->runs; link; link = link->next) {
        PangoGlyphItem *run = link->data;
        PangoFontDescription *desc = pango_font_describe(run->item->analysis.font);
        s->runs[i++] = (Run){run, g_strdup(pango_font_description_get_family(desc)), x};
        pango_font_description_free(desc);
        x += points(pango_glyph_string_get_width(run->glyphs));
    }
    return (STLineInfo){points(logical.width), -points(logical.y),
                        points(logical.height + logical.y), s->count, lineBytes};
}

STRunInfo st_text_run(STLayout *s, int i) {
    if (i < 0 || i >= s->count) return (STRunInfo){0};
    Run r = s->runs[i];
    PangoItem *item = r.item->item;
    return (STRunInfo){item->offset, item->length, r.item->glyphs->num_glyphs,
                       item->analysis.level & 1, r.x,
                       points(pango_glyph_string_get_width(r.item->glyphs)), r.family};
}

void st_text_glyphs(STLayout *s, int i, STGlyph *out) {
    if (i < 0 || i >= s->count) return;
    Run r = s->runs[i];
    PangoGlyphString *glyphs = r.item->glyphs;
    double x = r.x;
    for (int k = 0; k < glyphs->num_glyphs; k++) {
        PangoGlyphInfo info = glyphs->glyphs[k];
        out[k] = (STGlyph){info.glyph, r.item->item->offset + glyphs->log_clusters[k],
                           x + points(info.geometry.x_offset), -points(info.geometry.y_offset) + points(r.item->y_offset),
                           points(info.geometry.width)};
        x += out[k].advance;
    }
}

void st_text_paint(STLayout *s, int i, int start, int count, cairo_t *cr, int path) {
    if (i < 0 || i >= s->count) return;
    Run r = s->runs[i];
    PangoGlyphString glyphs = *r.item->glyphs;
    if (start < 0 || count < 0 || start > glyphs.num_glyphs - count) return;
    double x = r.x;
    for (int j = 0; j < start; j++) x += points(glyphs.glyphs[j].geometry.width);
    glyphs.glyphs += start;
    glyphs.log_clusters += start;
    glyphs.num_glyphs = count;
    cairo_move_to(cr, x, -points(r.item->y_offset));
    PangoFont *font = r.item->item->analysis.font;
    if (path) pango_cairo_glyph_string_path(cr, font, &glyphs);
    else pango_cairo_show_glyph_string(cr, font, &glyphs);
}

double st_text_cursor(STLayout *s, int index, double *other) {
    PangoRectangle strong, weak;
    pango_layout_get_cursor_pos(s->layout, index, &strong, &weak);
    if (other) *other = points(weak.x);
    return points(strong.x);
}

int st_text_index(STLayout *s, double x) {
    int index, trailing;
    pango_layout_xy_to_index(s->layout, units(x), 0, &index, &trailing);
    const char *text = pango_layout_get_text(s->layout);
    const char *p = text + index;
    while (*p && trailing-- > 0) p = g_utf8_next_char(p);
    return (int)(p - text);
}

static cairo_status_t append_bytes(void *buf, const unsigned char *data, unsigned length) {
    g_byte_array_append(buf, data, length);
    return CAIRO_STATUS_SUCCESS;
}
int st_bitmap_png(cairo_surface_t *surface, unsigned char **bytes, unsigned long *length) {
    GByteArray *buf = g_byte_array_new();
    cairo_status_t status = cairo_surface_write_to_png_stream(surface, append_bytes, buf);
    if (status != CAIRO_STATUS_SUCCESS) { g_byte_array_unref(buf); return 0; }
    *length = buf->len;
    *bytes = g_byte_array_free(buf, FALSE);
    return 1;
}
void st_bitmap_free(void *bytes) { g_free(bytes); }

typedef struct { const unsigned char *data; size_t length; } Reader;
static cairo_status_t read_chunk(void *closure, unsigned char *data, unsigned length) {
    Reader *reader = closure;
    if (length > reader->length) return CAIRO_STATUS_READ_ERROR;
    memcpy(data, reader->data, length);
    reader->length -= length;
    reader->data += length;
    return CAIRO_STATUS_SUCCESS;
}
cairo_surface_t *st_load_png(const unsigned char *data, size_t count) {
    if (!data || count < 24 || memcmp(data,"\x89PNG\r\n\x1a\n",8)) return NULL;
    uint32_t w, h;
    memcpy(&w,data+16,4);
    memcpy(&h,data+20,4);
    if ((uint64_t)GUINT32_FROM_BE(w) * GUINT32_FROM_BE(h) > 16777216) return NULL;
    Reader reader = {data,count};
    cairo_surface_t *surface = cairo_image_surface_create_from_png_stream(read_chunk,&reader);
    if (cairo_surface_status(surface) == CAIRO_STATUS_SUCCESS) return surface;
    cairo_surface_destroy(surface);
    return NULL;
}

static cairo_user_data_key_t surface_data_key;
cairo_surface_t *st_bitmap_create(int width, int height) {
    if (width <= 0 || height <= 0 || width > 16384 || height > 16384 ||
        width * height > 16777216) return NULL;
    int stride = (width * 4 + 63) & ~63;
    unsigned char *data = calloc(height, stride);
    if (!data) return NULL;
    cairo_surface_t *surface = cairo_image_surface_create_for_data(
        data, CAIRO_FORMAT_ARGB32, width, height, stride);
    if (cairo_surface_set_user_data(surface, &surface_data_key, data, free) != CAIRO_STATUS_SUCCESS) {
        cairo_surface_destroy(surface);
        free(data);
        return NULL;
    }
    return surface;
}

// Cairo stores premultiplied BGRA on little-endian Linux. External layouts
// may be 0 = BGRA, 1 = ARGB, 2 = RGBA or 3 = gray.
void st_bitmap_export(cairo_surface_t *surface, unsigned char *dest, int stride, int format) {
    int w = cairo_image_surface_get_width(surface), h = cairo_image_surface_get_height(surface);
    if (!dest || stride < (format == 3 ? w : w*4)) return;
    cairo_surface_flush(surface);
    for (int y=0; y<h; y++) {
        const unsigned char *p = cairo_image_surface_get_data(surface) + (size_t)y*cairo_image_surface_get_stride(surface);
        unsigned char *q = dest + (size_t)y*stride;
        for (int x=0; x<w; x++, p+=4) {
            switch (format) {
            case 1: q[0]=p[3]; q[1]=p[2]; q[2]=p[1]; q[3]=p[0]; q+=4; break;
            case 2: q[0]=p[2]; q[1]=p[1]; q[2]=p[0]; q[3]=p[3]; q+=4; break;
            case 3: *q++=(54*p[2]+183*p[1]+19*p[0]+128)>>8; break;
            default: memcpy(q,p,4); q+=4;
            }
        }
    }
}

void st_bitmap_import(cairo_surface_t *surface, const unsigned char *src, int stride, int format) {
    int w = cairo_image_surface_get_width(surface), h = cairo_image_surface_get_height(surface);
    if (!src || stride < (format == 3 ? w : w*4)) return;
    cairo_surface_flush(surface);
    for (int y=0; y<h; y++) {
        const unsigned char *p = src + (size_t)y*stride;
        unsigned char *q = cairo_image_surface_get_data(surface) + (size_t)y*cairo_image_surface_get_stride(surface);
        for (int x=0; x<w; x++, q+=4) {
            switch (format) {
            case 1: q[0]=p[3]; q[1]=p[2]; q[2]=p[1]; q[3]=p[0]; p+=4; break;
            case 2: q[0]=p[2]; q[1]=p[1]; q[2]=p[0]; q[3]=p[3]; p+=4; break;
            case 3: q[0]=q[1]=q[2]=*p++; q[3]=255; break;
            default: memcpy(q,p,4); p+=4;
            }
        }
    }
    cairo_surface_mark_dirty(surface);
}

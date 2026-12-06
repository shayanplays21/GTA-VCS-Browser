// WebGL 2 / OpenGL ES 3.00 RHI backend.
#include "rhi/rhi.h"

#include <SDL3/SDL.h>
#include <GLES3/gl3.h>
#if defined(__EMSCRIPTEN__)
#include <emscripten/html5.h>
#endif
#include "imgui.h"
#include "imgui_impl_opengl3.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

namespace rhi
{
namespace
{
    struct WebGLTexture final : Texture
    {
        GLuint object = 0;
        bool renderbuffer = false;
        GLenum internalFormat = GL_RGBA8;
        GLenum pixelFormat = GL_RGBA;
        GLenum pixelType = GL_UNSIGNED_BYTE;
        void setDesc(const TextureDesc &desc) { m_desc = desc; }
        ~WebGLTexture() override
        {
            if (!object) return;
            if (renderbuffer) glDeleteRenderbuffers(1, &object);
            else glDeleteTextures(1, &object);
        }
    };

    struct WebGLBuffer final : Buffer
    {
        GLuint object = 0;
        GLenum target = GL_ARRAY_BUFFER;
        void setDesc(const BufferDesc &desc) { m_desc = desc; }
        ~WebGLBuffer() override { if (object) glDeleteBuffers(1, &object); }
    };

    struct WebGLSampler final : Sampler
    {
        GLuint object = 0;
        ~WebGLSampler() override { if (object) glDeleteSamplers(1, &object); }
    };

    struct WebGLPipeline final : Pipeline
    {
        GLuint program = 0;
        PipelineDesc desc;
        ~WebGLPipeline() override { if (program) glDeleteProgram(program); }
    };

    GLenum glFormat(Format format, GLenum &external, GLenum &type)
    {
        switch (format)
        {
        case Format::RGBA8: external = GL_RGBA; type = GL_UNSIGNED_BYTE; return GL_RGBA8;
        case Format::R32F: external = GL_RED; type = GL_FLOAT; return GL_R32F;
        case Format::D32F: external = GL_DEPTH_COMPONENT; type = GL_FLOAT; return GL_DEPTH_COMPONENT32F;
        default: external = GL_RGBA; type = GL_UNSIGNED_BYTE; return GL_RGBA8;
        }
    }

    GLenum glCompare(Compare c)
    {
        switch (c)
        {
        case Compare::Never: return GL_NEVER;
        case Compare::Less: return GL_LESS;
        case Compare::Equal: return GL_EQUAL;
        case Compare::LessEqual: return GL_LEQUAL;
        case Compare::Greater: return GL_GREATER;
        case Compare::NotEqual: return GL_NOTEQUAL;
        case Compare::GreaterEqual: return GL_GEQUAL;
        default: return GL_ALWAYS;
        }
    }

    GLenum glBlendFactor(BlendFactor f, bool dualSource)
    {
        switch (f)
        {
        case BlendFactor::Zero: return GL_ZERO;
        case BlendFactor::One: return GL_ONE;
        case BlendFactor::SrcAlpha: return GL_SRC_ALPHA;
        case BlendFactor::InvSrcAlpha: return GL_ONE_MINUS_SRC_ALPHA;
        case BlendFactor::DstAlpha: return GL_DST_ALPHA;
        case BlendFactor::InvDstAlpha: return GL_ONE_MINUS_DST_ALPHA;
        // WebGL 2 implementations without EXT_blend_func_extended cannot use these factors.
        case BlendFactor::Src1Alpha: return dualSource ? 0x8589 : GL_SRC_ALPHA; // GL_SRC1_ALPHA
        case BlendFactor::InvSrc1Alpha: return dualSource ? 0x88FB : GL_ONE_MINUS_SRC_ALPHA;
        case BlendFactor::Constant: return GL_CONSTANT_COLOR;
        case BlendFactor::InvConstant: return GL_ONE_MINUS_CONSTANT_COLOR;
        }
        return GL_ONE;
    }

    GLenum glBlendOp(BlendOp op)
    {
        switch (op)
        {
        case BlendOp::Subtract: return GL_FUNC_SUBTRACT;
        case BlendOp::ReverseSubtract: return GL_FUNC_REVERSE_SUBTRACT;
        case BlendOp::Min: return GL_MIN;
        case BlendOp::Max: return GL_MAX;
        default: return GL_FUNC_ADD;
        }
    }

    GLenum glTopology(Topology t)
    {
        switch (t)
        {
        case Topology::TriangleStrip: return GL_TRIANGLE_STRIP;
        case Topology::Lines: return GL_LINES;
        case Topology::Points: return GL_POINTS;
        default: return GL_TRIANGLES;
        }
    }

    GLuint compile(GLenum stage, ShaderCode code, std::string &error)
    {
        if (!code.data || !code.size)
        {
            error = "empty GLSL ES shader";
            return 0;
        }
        GLuint shader = glCreateShader(stage);
        const GLchar *source = static_cast<const GLchar *>(code.data);
        const GLint length = static_cast<GLint>(code.size);
        glShaderSource(shader, 1, &source, &length);
        glCompileShader(shader);
        GLint ok = GL_FALSE;
        glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
        if (!ok)
        {
            GLint n = 0;
            glGetShaderiv(shader, GL_INFO_LOG_LENGTH, &n);
            std::string log(static_cast<size_t>(std::max(1, n)), '\0');
            glGetShaderInfoLog(shader, n, nullptr, log.data());
            error = log;
            glDeleteShader(shader);
            return 0;
        }
        return shader;
    }

    void attachTexture(GLenum attachment, WebGLTexture &texture)
    {
        if (texture.renderbuffer)
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, attachment, GL_RENDERBUFFER, texture.object);
        else
            glFramebufferTexture2D(GL_FRAMEBUFFER, attachment, GL_TEXTURE_2D, texture.object, 0);
    }

    class WebGLDevice final : public Device
    {
    public:
        explicit WebGLDevice(const DeviceDesc &desc) : m_window(static_cast<SDL_Window *>(desc.nativeWindow)),
            m_width(desc.width), m_height(desc.height), m_offscreen(desc.offscreen)
        {
#if defined(__EMSCRIPTEN__)
            const EMSCRIPTEN_WEBGL_CONTEXT_HANDLE context = emscripten_webgl_get_current_context();
            emscripten_webgl_enable_extension(context, "EXT_color_buffer_float");
            emscripten_webgl_enable_extension(context, "OES_texture_float_linear");
            emscripten_webgl_enable_extension(context, "EXT_blend_func_extended");
#endif
            const auto *renderer = reinterpret_cast<const char *>(glGetString(GL_RENDERER));
            m_adapter = renderer ? renderer : "WebGL 2";
            GLint extensionCount = 0;
            glGetIntegerv(GL_NUM_EXTENSIONS, &extensionCount);
            for (GLint i = 0; i < extensionCount; ++i)
            {
                const auto *extension = reinterpret_cast<const char *>(glGetStringi(GL_EXTENSIONS, static_cast<GLuint>(i)));
                if (extension && std::strcmp(extension, "GL_EXT_blend_func_extended") == 0)
                    m_dualSourceBlend = true;
            }
            glGenFramebuffers(1, &m_framebuffer);
            glGenFramebuffers(1, &m_readFramebuffer);
            glGenFramebuffers(1, &m_drawFramebuffer);
            glDisable(GL_CULL_FACE);
            glDisable(GL_DITHER);
            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
            if (m_window) SDL_GL_SetSwapInterval(1);
        }

        ~WebGLDevice() override
        {
            uiShutdown();
            if (m_framebuffer) glDeleteFramebuffers(1, &m_framebuffer);
            if (m_readFramebuffer) glDeleteFramebuffers(1, &m_readFramebuffer);
            if (m_drawFramebuffer) glDeleteFramebuffers(1, &m_drawFramebuffer);
        }

        Backend backend() const override { return Backend::WebGL; }
        const std::string &adapterName() const override { return m_adapter; }

        std::unique_ptr<Texture> createTexture(const TextureDesc &desc, const void *data = nullptr, uint32_t rowPitch = 0) override
        {
            auto texture = std::make_unique<WebGLTexture>();
            texture->setDesc(desc);
            texture->internalFormat = glFormat(desc.format, texture->pixelFormat, texture->pixelType);
            if (desc.samples > 1)
            {
                texture->renderbuffer = true;
                glGenRenderbuffers(1, &texture->object);
                glBindRenderbuffer(GL_RENDERBUFFER, texture->object);
                glRenderbufferStorageMultisample(GL_RENDERBUFFER, static_cast<GLsizei>(desc.samples),
                                                 texture->internalFormat, desc.width, desc.height);
                return texture;
            }
            glGenTextures(1, &texture->object);
            glBindTexture(GL_TEXTURE_2D, texture->object);
            const uint32_t levels = desc.mipLevels == 0
                ? static_cast<uint32_t>(1 + std::floor(std::log2(std::max(desc.width, desc.height))))
                : std::max(1u, desc.mipLevels);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_BASE_LEVEL, 0);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, static_cast<GLint>(levels - 1));
            glTexImage2D(GL_TEXTURE_2D, 0, texture->internalFormat, desc.width, desc.height, 0,
                         texture->pixelFormat, texture->pixelType, nullptr);
            if (data)
            {
                const uint32_t bpp = bytesPerPixel(desc.format);
                const uint32_t rowBytes = desc.width * bpp;
                const uint32_t pitch = rowPitch ? rowPitch : rowBytes;
                const bool renderTarget = (desc.usage & UsageRenderTarget) != 0;
                std::vector<uint8_t> flipped;
                const void *upload = data;
                if (renderTarget)
                {
                    flipped.resize(static_cast<size_t>(pitch) * desc.height);
                    const auto *source = static_cast<const uint8_t *>(data);
                    for (uint32_t row = 0; row < desc.height; ++row)
                        std::memcpy(flipped.data() + static_cast<size_t>(row) * pitch,
                                    source + static_cast<size_t>(desc.height - 1 - row) * pitch, rowBytes);
                    upload = flipped.data();
                }
                if (rowPitch) glPixelStorei(GL_UNPACK_ROW_LENGTH, static_cast<GLint>(pitch / bpp));
                glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, desc.width, desc.height,
                                texture->pixelFormat, texture->pixelType, upload);
                if (rowPitch) glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);
            }
            glBindTexture(GL_TEXTURE_2D, 0);
            return texture;
        }

        void updateTexture(Texture &base, uint32_t x, uint32_t y, uint32_t width, uint32_t height,
                           const void *data, uint32_t rowPitch = 0) override
        {
            auto &t = static_cast<WebGLTexture &>(base);
            if (t.renderbuffer) return;
            glBindTexture(GL_TEXTURE_2D, t.object);
            const uint32_t bpp = bytesPerPixel(t.desc().format);
            const uint32_t rowBytes = width * bpp;
            const uint32_t pitch = rowPitch ? rowPitch : rowBytes;
            const bool renderTarget = (t.desc().usage & UsageRenderTarget) != 0;
            std::vector<uint8_t> flipped;
            const void *upload = data;
            const GLint uploadY = renderTarget ? static_cast<GLint>(t.desc().height - y - height) : static_cast<GLint>(y);
            if (renderTarget)
            {
                flipped.resize(static_cast<size_t>(pitch) * height);
                const auto *source = static_cast<const uint8_t *>(data);
                for (uint32_t row = 0; row < height; ++row)
                    std::memcpy(flipped.data() + static_cast<size_t>(row) * pitch,
                                source + static_cast<size_t>(height - 1 - row) * pitch, rowBytes);
                upload = flipped.data();
            }
            if (rowPitch) glPixelStorei(GL_UNPACK_ROW_LENGTH, static_cast<GLint>(pitch / bpp));
            glTexSubImage2D(GL_TEXTURE_2D, 0, static_cast<GLint>(x), uploadY,
                            static_cast<GLsizei>(width), static_cast<GLsizei>(height),
                            t.pixelFormat, t.pixelType, upload);
            if (rowPitch) glPixelStorei(GL_UNPACK_ROW_LENGTH, 0);
            glBindTexture(GL_TEXTURE_2D, 0);
        }

        bool readTexture(Texture &base, uint32_t x, uint32_t y, uint32_t width, uint32_t height,
                         void *out, uint32_t rowPitch = 0) override
        {
            auto &t = static_cast<WebGLTexture &>(base);
            if (t.renderbuffer) return false;
            glBindFramebuffer(GL_FRAMEBUFFER, m_readFramebuffer);
            const bool depth = t.desc().format == Format::D32F;
            attachTexture(depth ? GL_DEPTH_ATTACHMENT : GL_COLOR_ATTACHMENT0, t);
            if (depth) { const GLenum none = GL_NONE; glDrawBuffers(1, &none); glReadBuffer(GL_NONE); }
            else { const GLenum color = GL_COLOR_ATTACHMENT0; glDrawBuffers(1, &color); glReadBuffer(color); }
            const uint32_t bpp = bytesPerPixel(t.desc().format);
            const uint32_t pitch = rowPitch ? rowPitch : width * bpp;
            const bool renderTarget = (t.desc().usage & UsageRenderTarget) != 0;
            if (rowPitch) glPixelStorei(GL_PACK_ROW_LENGTH, static_cast<GLint>(rowPitch / bpp));
            const GLint readY = renderTarget ? static_cast<GLint>(t.desc().height - y - height) : static_cast<GLint>(y);
            glReadPixels(static_cast<GLint>(x), readY, static_cast<GLsizei>(width), static_cast<GLsizei>(height),
                         t.pixelFormat, t.pixelType, out);
            if (rowPitch) glPixelStorei(GL_PACK_ROW_LENGTH, 0);
            const bool ok = glGetError() == GL_NO_ERROR;
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
            if (ok && renderTarget && height > 1)
            {
                auto *pixels = static_cast<uint8_t *>(out);
                std::vector<uint8_t> row(width * bpp);
                for (uint32_t top = 0, bottom = height - 1; top < bottom; ++top, --bottom)
                {
                    std::memcpy(row.data(), pixels + static_cast<size_t>(top) * pitch, row.size());
                    std::memcpy(pixels + static_cast<size_t>(top) * pitch,
                                pixels + static_cast<size_t>(bottom) * pitch, row.size());
                    std::memcpy(pixels + static_cast<size_t>(bottom) * pitch, row.data(), row.size());
                }
            }
            return ok;
        }

        void copyTexture(Texture &dstBase, uint32_t dx, uint32_t dy, Texture &srcBase, uint32_t sx, uint32_t sy,
                         uint32_t width, uint32_t height) override
        {
            auto &dst = static_cast<WebGLTexture &>(dstBase);
            auto &src = static_cast<WebGLTexture &>(srcBase);
            const bool depth = src.desc().format == Format::D32F;
            const GLenum attachment = depth ? GL_DEPTH_ATTACHMENT : GL_COLOR_ATTACHMENT0;
            const GLbitfield mask = depth ? GL_DEPTH_BUFFER_BIT : GL_COLOR_BUFFER_BIT;
            glBindFramebuffer(GL_READ_FRAMEBUFFER, m_readFramebuffer);
            attachTexture(attachment, src);
            glBindFramebuffer(GL_DRAW_FRAMEBUFFER, m_drawFramebuffer);
            attachTexture(attachment, dst);
            if (depth) { const GLenum none = GL_NONE; glDrawBuffers(1, &none); glReadBuffer(GL_NONE); }
            else { const GLenum color = GL_COLOR_ATTACHMENT0; glDrawBuffers(1, &color); glReadBuffer(color); }
            const bool srcRenderTarget = (src.desc().usage & UsageRenderTarget) != 0;
            const bool dstRenderTarget = (dst.desc().usage & UsageRenderTarget) != 0;
            const GLint srcY0 = srcRenderTarget ? static_cast<GLint>(src.desc().height - sy) : static_cast<GLint>(sy);
            const GLint srcY1 = srcRenderTarget ? static_cast<GLint>(src.desc().height - sy - height) : static_cast<GLint>(sy + height);
            const GLint dstY0 = dstRenderTarget ? static_cast<GLint>(dst.desc().height - dy) : static_cast<GLint>(dy);
            const GLint dstY1 = dstRenderTarget ? static_cast<GLint>(dst.desc().height - dy - height) : static_cast<GLint>(dy + height);
            glBlitFramebuffer(static_cast<GLint>(sx), srcY0, static_cast<GLint>(sx + width), srcY1,
                              static_cast<GLint>(dx), dstY0, static_cast<GLint>(dx + width), dstY1, mask, GL_NEAREST);
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
        }

        void resolveTexture(Texture &dstBase, Texture &srcBase) override
        {
            auto &dst = static_cast<WebGLTexture &>(dstBase);
            auto &src = static_cast<WebGLTexture &>(srcBase);
            const bool depth = src.desc().format == Format::D32F;
            const GLenum attachment = depth ? GL_DEPTH_ATTACHMENT : GL_COLOR_ATTACHMENT0;
            const GLbitfield mask = depth ? GL_DEPTH_BUFFER_BIT : GL_COLOR_BUFFER_BIT;
            glBindFramebuffer(GL_READ_FRAMEBUFFER, m_readFramebuffer);
            attachTexture(attachment, src);
            glBindFramebuffer(GL_DRAW_FRAMEBUFFER, m_drawFramebuffer);
            attachTexture(attachment, dst);
            if (depth) { const GLenum none = GL_NONE; glDrawBuffers(1, &none); glReadBuffer(GL_NONE); }
            else { const GLenum color = GL_COLOR_ATTACHMENT0; glDrawBuffers(1, &color); glReadBuffer(color); }
            const bool srcRenderTarget = (src.desc().usage & UsageRenderTarget) != 0;
            const bool dstRenderTarget = (dst.desc().usage & UsageRenderTarget) != 0;
            const GLint srcY0 = srcRenderTarget ? static_cast<GLint>(src.desc().height) : 0;
            const GLint srcY1 = srcRenderTarget ? 0 : static_cast<GLint>(src.desc().height);
            const GLint dstY0 = dstRenderTarget ? static_cast<GLint>(dst.desc().height) : 0;
            const GLint dstY1 = dstRenderTarget ? 0 : static_cast<GLint>(dst.desc().height);
            glBlitFramebuffer(0, srcY0, static_cast<GLint>(src.desc().width), srcY1,
                              0, dstY0, static_cast<GLint>(dst.desc().width), dstY1, mask, GL_NEAREST);
            glBindFramebuffer(GL_FRAMEBUFFER, 0);
        }

        void generateMips(Texture &base) override
        {
            auto &t = static_cast<WebGLTexture &>(base);
            if (t.renderbuffer) return;
            glBindTexture(GL_TEXTURE_2D, t.object);
            glGenerateMipmap(GL_TEXTURE_2D);
            glBindTexture(GL_TEXTURE_2D, 0);
        }

        std::unique_ptr<Texture> createTextureLevels(const TextureDesc &desc, const void *const *levels,
                                                     uint32_t levelCount) override
        {
            TextureDesc d = desc;
            d.mipLevels = levelCount;
            auto texture = std::make_unique<WebGLTexture>();
            texture->setDesc(d);
            texture->internalFormat = glFormat(d.format, texture->pixelFormat, texture->pixelType);
            glGenTextures(1, &texture->object);
            glBindTexture(GL_TEXTURE_2D, texture->object);
            for (uint32_t level = 0; level < levelCount; ++level)
            {
                const uint32_t w = std::max(1u, d.width >> level);
                const uint32_t h = std::max(1u, d.height >> level);
                glTexImage2D(GL_TEXTURE_2D, level, texture->internalFormat, w, h, 0,
                             texture->pixelFormat, texture->pixelType, levels[level]);
            }
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, static_cast<GLint>(levelCount - 1));
            glBindTexture(GL_TEXTURE_2D, 0);
            return texture;
        }

        std::unique_ptr<Buffer> createBuffer(const BufferDesc &desc, const void *data = nullptr) override
        {
            auto buffer = std::make_unique<WebGLBuffer>();
            buffer->setDesc(desc);
            buffer->target = desc.usage == BufferUsage::Constant ? GL_UNIFORM_BUFFER :
                             desc.usage == BufferUsage::Index ? GL_ELEMENT_ARRAY_BUFFER : GL_ARRAY_BUFFER;
            glGenBuffers(1, &buffer->object);
            glBindBuffer(buffer->target, buffer->object);
            glBufferData(buffer->target, static_cast<GLsizeiptr>(desc.size), data,
                         desc.dynamic ? GL_DYNAMIC_DRAW : GL_STATIC_DRAW);
            glBindBuffer(buffer->target, 0);
            return buffer;
        }

        void updateBuffer(Buffer &base, const void *data, size_t size) override
        {
            auto &b = static_cast<WebGLBuffer &>(base);
            glBindBuffer(b.target, b.object);
            glBufferData(b.target, static_cast<GLsizeiptr>(size), data, GL_DYNAMIC_DRAW);
            glBindBuffer(b.target, 0);
        }

        std::unique_ptr<Sampler> createSampler(const SamplerDesc &desc) override
        {
            auto sampler = std::make_unique<WebGLSampler>();
            glGenSamplers(1, &sampler->object);
            const GLint filter = desc.filter == Filter::Linear ? GL_LINEAR : GL_NEAREST;
            glSamplerParameteri(sampler->object, GL_TEXTURE_MIN_FILTER, filter);
            glSamplerParameteri(sampler->object, GL_TEXTURE_MAG_FILTER, filter);
            glSamplerParameteri(sampler->object, GL_TEXTURE_WRAP_S, desc.wrapU == Wrap::Repeat ? GL_REPEAT : GL_CLAMP_TO_EDGE);
            glSamplerParameteri(sampler->object, GL_TEXTURE_WRAP_T, desc.wrapV == Wrap::Repeat ? GL_REPEAT : GL_CLAMP_TO_EDGE);
            return sampler;
        }

        std::unique_ptr<Pipeline> createPipeline(const PipelineDesc &desc) override
        {
            std::string error;
            GLuint vs = compile(GL_VERTEX_SHADER, desc.vertex, error);
            if (!vs) { std::fprintf(stderr, "[webgl] vertex shader: %s\n", error.c_str()); return nullptr; }
            GLuint ps = compile(GL_FRAGMENT_SHADER, desc.pixel, error);
            if (!ps) { std::fprintf(stderr, "[webgl] fragment shader: %s\n", error.c_str()); glDeleteShader(vs); return nullptr; }
            auto pipeline = std::make_unique<WebGLPipeline>();
            pipeline->desc = desc;
            pipeline->program = glCreateProgram();
            glAttachShader(pipeline->program, vs);
            glAttachShader(pipeline->program, ps);
            glLinkProgram(pipeline->program);
            glDeleteShader(vs);
            glDeleteShader(ps);
            GLint ok = GL_FALSE;
            glGetProgramiv(pipeline->program, GL_LINK_STATUS, &ok);
            if (!ok)
            {
                GLint n = 0; glGetProgramiv(pipeline->program, GL_INFO_LOG_LENGTH, &n);
                std::string log(static_cast<size_t>(std::max(1, n)), '\0');
                glGetProgramInfoLog(pipeline->program, n, nullptr, log.data());
                std::fprintf(stderr, "[webgl] program link: %s\n", log.c_str());
                return nullptr;
            }
            // SPIRV-Cross emits uniform blocks and samplers in binding order. Map them to the
            // explicit RHI slots used by setConstants / setTexture.
            GLint blocks = 0;
            glGetProgramiv(pipeline->program, GL_ACTIVE_UNIFORM_BLOCKS, &blocks);
            for (GLint i = 0; i < blocks; ++i)
                glUniformBlockBinding(pipeline->program, static_cast<GLuint>(i), static_cast<GLuint>(i));
            GLint uniforms = 0, maxName = 0;
            glGetProgramiv(pipeline->program, GL_ACTIVE_UNIFORMS, &uniforms);
            glGetProgramiv(pipeline->program, GL_ACTIVE_UNIFORM_MAX_LENGTH, &maxName);
            std::vector<GLchar> name(static_cast<size_t>(std::max(1, maxName)));
            GLuint samplerSlot = 0;
            for (GLint i = 0; i < uniforms; ++i)
            {
                GLsizei length = 0; GLint size = 0; GLenum type = 0;
                glGetActiveUniform(pipeline->program, static_cast<GLuint>(i), maxName, &length, &size, &type, name.data());
                if (type == GL_SAMPLER_2D || type == GL_SAMPLER_2D_SHADOW || type == GL_INT_SAMPLER_2D || type == GL_UNSIGNED_INT_SAMPLER_2D)
                {
                    const GLint location = glGetUniformLocation(pipeline->program, name.data());
                    if (location >= 0) { glUseProgram(pipeline->program); glUniform1i(location, static_cast<GLint>(samplerSlot)); }
                    ++samplerSlot;
                }
            }
            glUseProgram(0);
            return pipeline;
        }

        void beginPass(const PassDesc &pass) override
        {
            m_targetHeight = pass.color ? pass.color->desc().height : pass.depth ? pass.depth->desc().height : m_height;
            if (pass.color || pass.depth)
            {
                glBindFramebuffer(GL_FRAMEBUFFER, m_framebuffer);
                if (pass.color) attachTexture(GL_COLOR_ATTACHMENT0, static_cast<WebGLTexture &>(*pass.color));
                else { const GLenum none = GL_NONE; glDrawBuffers(1, &none); }
                if (pass.depth) attachTexture(GL_DEPTH_ATTACHMENT, static_cast<WebGLTexture &>(*pass.depth));
                if (pass.depthOnly) { const GLenum none = GL_NONE; glDrawBuffers(1, &none); glReadBuffer(GL_NONE); }
                else { const GLenum draw = GL_COLOR_ATTACHMENT0; glDrawBuffers(1, &draw); }
                const GLenum status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
                if (status != GL_FRAMEBUFFER_COMPLETE)
                    std::fprintf(stderr, "[webgl] incomplete framebuffer: 0x%x\n", status);
            }
            else glBindFramebuffer(GL_FRAMEBUFFER, 0);

            GLbitfield clear = 0;
            if (pass.clearColor && !pass.depthOnly)
            {
                glClearBufferfv(GL_COLOR, 0, pass.clearRgba);
                clear |= GL_COLOR_BUFFER_BIT;
            }
            if (pass.clearDepth && pass.depth)
            {
                glClearBufferfv(GL_DEPTH, 0, &pass.clearDepthValue);
                clear |= GL_DEPTH_BUFFER_BIT;
            }
            (void)clear;
        }

        void endPass() override { glBindFramebuffer(GL_FRAMEBUFFER, 0); }

        void setViewport(float x, float y, float width, float height) override
        {
            glViewport(static_cast<GLint>(x), m_targetHeight - static_cast<GLint>(y + height),
                       static_cast<GLsizei>(width), static_cast<GLsizei>(height));
        }

        void setScissor(int x, int y, int width, int height) override
        {
            glScissor(x, m_targetHeight - y - height, width, height);
        }

        void setBlendConstant(const float rgba[4]) override { glBlendColor(rgba[0], rgba[1], rgba[2], rgba[3]); }

        void setPipeline(Pipeline &base) override
        {
            auto &p = static_cast<WebGLPipeline &>(base);
            m_pipeline = &p;
            glUseProgram(p.program);
            if (p.desc.blend.enable)
            {
                glEnable(GL_BLEND);
                glBlendEquationSeparate(glBlendOp(p.desc.blend.colorOp), glBlendOp(p.desc.blend.alphaOp));
                glBlendFuncSeparate(glBlendFactor(p.desc.blend.srcColor, m_dualSourceBlend), glBlendFactor(p.desc.blend.dstColor, m_dualSourceBlend),
                                    glBlendFactor(p.desc.blend.srcAlpha, m_dualSourceBlend), glBlendFactor(p.desc.blend.dstAlpha, m_dualSourceBlend));
            }
            else glDisable(GL_BLEND);
            if (p.desc.depth.test) { glEnable(GL_DEPTH_TEST); glDepthFunc(glCompare(p.desc.depth.func)); }
            else glDisable(GL_DEPTH_TEST);
            glDepthMask(p.desc.depth.write ? GL_TRUE : GL_FALSE);
            if (p.desc.scissor) glEnable(GL_SCISSOR_TEST); else glDisable(GL_SCISSOR_TEST);
            glColorMask((p.desc.blend.writeMask & 1) != 0, (p.desc.blend.writeMask & 2) != 0,
                        (p.desc.blend.writeMask & 4) != 0, (p.desc.blend.writeMask & 8) != 0);
        }

        void setVertexBuffer(Buffer &base, uint32_t offset = 0) override
        {
            auto &b = static_cast<WebGLBuffer &>(base);
            m_vertexBuffer = &b;
            m_vertexOffset = offset;
            glBindBuffer(GL_ARRAY_BUFFER, b.object);
            if (!m_pipeline) return;
            for (GLuint i = 0; i < m_pipeline->desc.attributes.size(); ++i)
            {
                const auto &a = m_pipeline->desc.attributes[i];
                GLint count = 4; GLenum type = GL_FLOAT; GLboolean normalized = GL_FALSE;
                switch (a.format)
                {
                case VertexFormat::Float1: count = 1; break;
                case VertexFormat::Float2: count = 2; break;
                case VertexFormat::Float3: count = 3; break;
                case VertexFormat::Float4: count = 4; break;
                case VertexFormat::UByte4Norm: count = 4; type = GL_UNSIGNED_BYTE; normalized = GL_TRUE; break;
                case VertexFormat::UInt1: count = 1; type = GL_UNSIGNED_INT; break;
                }
                glEnableVertexAttribArray(i);
                const uintptr_t ptr = static_cast<uintptr_t>(offset + a.offset);
                if (a.format == VertexFormat::UInt1)
                    glVertexAttribIPointer(i, count, type, static_cast<GLsizei>(m_pipeline->desc.stride), reinterpret_cast<const void *>(ptr));
                else
                    glVertexAttribPointer(i, count, type, normalized, static_cast<GLsizei>(m_pipeline->desc.stride), reinterpret_cast<const void *>(ptr));
            }
        }

        void setIndexBuffer(Buffer &base, bool uint32Indices) override
        {
            m_index32 = uint32Indices;
            glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, static_cast<WebGLBuffer &>(base).object);
        }

        void setTexture(uint32_t slot, Texture *texture, Sampler *sampler) override
        {
            glActiveTexture(GL_TEXTURE0 + slot);
            glBindTexture(GL_TEXTURE_2D, texture ? static_cast<WebGLTexture *>(texture)->object : 0);
            glBindSampler(slot, sampler ? static_cast<WebGLSampler *>(sampler)->object : 0);
        }

        void setConstants(uint32_t slot, Buffer &base) override
        {
            glBindBufferBase(GL_UNIFORM_BUFFER, slot, static_cast<WebGLBuffer &>(base).object);
        }

        void draw(uint32_t vertexCount, uint32_t firstVertex = 0) override
        {
            if (m_pipeline) glDrawArrays(glTopology(m_pipeline->desc.topology), static_cast<GLint>(firstVertex), static_cast<GLsizei>(vertexCount));
        }

        void drawIndexed(uint32_t indexCount, uint32_t firstIndex = 0, int32_t baseVertex = 0) override
        {
            if (!m_pipeline) return;
            const GLenum type = m_index32 ? GL_UNSIGNED_INT : GL_UNSIGNED_SHORT;
            const uintptr_t offset = static_cast<uintptr_t>(firstIndex) * (m_index32 ? 4u : 2u);
            if (baseVertex != 0 && m_vertexBuffer && m_pipeline)
                setVertexBuffer(*m_vertexBuffer, static_cast<uint32_t>(static_cast<int64_t>(m_vertexOffset) +
                    static_cast<int64_t>(baseVertex) * m_pipeline->desc.stride));
            glDrawElements(glTopology(m_pipeline->desc.topology), static_cast<GLsizei>(indexCount), type, reinterpret_cast<const void *>(offset));
        }

        void pushMarker(const char *) override {}
        void popMarker() override {}

        void backbufferSize(uint32_t &width, uint32_t &height) const override
        {
            int w = 0, h = 0;
            if (m_window) SDL_GetWindowSizeInPixels(m_window, &w, &h);
            width = static_cast<uint32_t>(std::max(0, w));
            height = static_cast<uint32_t>(std::max(0, h));
        }

        void resize(uint32_t width, uint32_t height) override { m_width = width; m_height = height; }

        void present(PresentMode mode) override
        {
            if (!m_window || m_offscreen) return;
            SDL_GL_SetSwapInterval(mode == PresentMode::Vsync ? 1 : 0);
            SDL_GL_SwapWindow(m_window);
        }

        bool uiInit() override { m_ui = ImGui_ImplOpenGL3_Init("#version 300 es"); return m_ui; }
        void uiNewFrame() override { if (m_ui) ImGui_ImplOpenGL3_NewFrame(); }
        void uiRender(void *drawData) override { if (m_ui) ImGui_ImplOpenGL3_RenderDrawData(static_cast<ImDrawData *>(drawData)); }
        void uiShutdown() override { if (m_ui) { ImGui_ImplOpenGL3_Shutdown(); m_ui = false; } }

    private:
        static uint32_t bytesPerPixel(Format f) { return f == Format::RGBA8 ? 4u : f == Format::R32F || f == Format::D32F ? 4u : 4u; }
        SDL_Window *m_window = nullptr;
        std::string m_adapter;
        uint32_t m_width = 0, m_height = 0, m_targetHeight = 0;
        bool m_offscreen = false, m_index32 = false, m_ui = false, m_dualSourceBlend = false;
        GLuint m_framebuffer = 0, m_readFramebuffer = 0, m_drawFramebuffer = 0;
        WebGLPipeline *m_pipeline = nullptr;
        WebGLBuffer *m_vertexBuffer = nullptr;
        uint32_t m_vertexOffset = 0;
    };
}

std::unique_ptr<Device> createWebGLDevice(const DeviceDesc &desc, std::string &error)
{
    if (!SDL_GL_GetCurrentContext())
    {
        error = "SDL WebGL2 context is not current";
        return nullptr;
    }
    auto device = std::make_unique<WebGLDevice>(desc);
    if (glGetError() != GL_NO_ERROR)
    {
        error = "WebGL2 device initialization failed";
        return nullptr;
    }
    return device;
}
} // namespace rhi

// OptiMako implementation of the MMJuno MMJ Cel Shader v1.03 variant.
// Reference: https://github.com/libretro/glsl-shaders/blob/master/cel/presets/MMJ_Cel_Shader_variant.glsl
// ReShade defaults and sRGB pipeline: https://pastebin.com/yW8RVTGX
uniform float Intensity < ui_type = "slider"; ui_min = 0.5; ui_max = 1.5; ui_step = 0.05; > = 1.0;
texture Frame : COLOR;
sampler ImageSampler { Texture = Frame; SRGBTexture = true; };

void Fullscreen(uint id : SV_VertexID, out float4 pos : SV_Position, out float2 uv : TEXCOORD)
{
    uv = float2((id << 1) & 2, id & 2);
    pos = float4(uv * float2(2, -2) + float2(-1, 1), 0, 1);
}

float3 chroma(float3 rgb)
{
    return (rgb + 0.05) / (rgb.r + rgb.g + rgb.b + 0.005);
}

float similarity(float3 base, float3 rgb)
{
    float3 delta = chroma(rgb) - base;
    return rcp(1.0 + dot(delta, delta) / 0.007);
}

float3 bands(float3 rgb)
{
    float lo = min(rgb.r, min(rgb.g, rgb.b));
    float hi = max(rgb.r, max(rgb.g, rgb.b));
    float light = (lo + hi) * 0.5;
    if (light <= 0.03) return float3(0, 0, 0);
    if (light > 0.97) return float3(1.2, 1.2, 1.2);

    // Keep hue by rescaling the RGB offset from neutral grey at the new
    // HSL lightness. This avoids converting hue to angles and back.
    float level = (floor(9.0 * light) + light) / 9.0;
    float gain = 1.15 * min(level, 1.0 - level) / min(light, 1.0 - light);
    return 1.2 * (level + (rgb - light) * gain);
}

float4 Cel(float4 pos : SV_Position, float2 uv : TEXCOORD) : SV_Target
{
    float2 dx = float2(BUFFER_RCP_WIDTH, 0);
    float2 dy = float2(0, BUFFER_RCP_HEIGHT);
    float4 pixel = tex2D(ImageSampler, uv);
    float3 n = tex2D(ImageSampler, uv - dy).rgb;
    float3 s = tex2D(ImageSampler, uv + dy).rgb;
    float3 w = tex2D(ImageSampler, uv - dx).rgb;
    float3 e = tex2D(ImageSampler, uv + dx).rgb;
    float3 nw = tex2D(ImageSampler, uv - dx - dy).rgb;
    float3 ne = tex2D(ImageSampler, uv + dx - dy).rgb;
    float3 sw = tex2D(ImageSampler, uv - dx + dy).rgb;
    float3 se = tex2D(ImageSampler, uv + dx + dy).rgb;
    float3 smoothRGB = (20.0 * pixel.rgb + 5.0 * (n+s+w+e) + 3.0 * (nw+ne+sw+se)) / 52.0;
    float3 base = chroma(smoothRGB);
    float axial = similarity(base,n) + similarity(base,s) + similarity(base,w) + similarity(base,e);
    float diagonal = similarity(base,nw) + similarity(base,ne) + similarity(base,sw) + similarity(base,se);
    float ink = max(0.2, pow((axial + diagonal) * 0.125, 0.75));
    float3 stylized = lerp(pixel.rgb * ink, bands(smoothRGB * ink), 0.5);
    return float4(saturate(lerp(pixel.rgb, stylized, Intensity)), pixel.a);
}

technique OptiMakoCel
{
    pass
    {
        VertexShader = Fullscreen;
        PixelShader = Cel;
        SRGBWriteEnable = true;
    }
}

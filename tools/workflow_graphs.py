"""Графи студії з параметрами для RTX 4070 SUPER."""

DREAMSHAPER = "dreamshaper_8.safetensors"
FLUX = "flux-2-klein-4b-fp8.safetensors"
QWEN = "qwen_3_4b.safetensors"
FLUX_VAE = "flux2-vae.safetensors"
WAN = "wan2.2_ti2v_5B_fp16.safetensors"
UMT5 = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
WAN_VAE = "wan2.2_vae.safetensors"
SAMPLE = "studio-sample.png"
MASK_SAMPLE = "studio-mask.png"
CHARACTER_SAMPLE = "studio-character.png"
PLINTH_SAMPLE = "studio-plinth-reference.png"
CHARACTER = (
    "Full-body front view of one original stylized game character, both boots visible, "
    "a small yellow robot courier with a round amber headlamp, two blue glass eyes, "
    "a red neck scarf, teal utility belt, and dark rounded boots. Neutral standing "
    "pose, arms at sides, centered on a solid muted lavender studio background."
)
NEGATIVE = "blur, watermark, text, deformed hands, duplicate subject, cropped feet"


def link(node, output=0):
    return [str(node), output]


def node(kind, /, title=None, **inputs):
    data = {"class_type": kind, "inputs": inputs}
    if title:
        data["_meta"] = {"title": title}
    return data


def image(filename=SAMPLE):
    return node("LoadImage", "Вхідне зображення", image=filename)


def encode(text, clip, title=None):
    return node("CLIPTextEncode", title, text=text, clip=clip)


def save(frame, name):
    return node("SaveImage", images=frame, filename_prefix=f"studio/{name}")


def dreamshaper(name, prompt, mode="text"):
    graph = {
        "1": node("CheckpointLoaderSimple", ckpt_name=DREAMSHAPER),
        "2": encode(prompt, link(1, 1), "Промпт"),
        "3": encode(NEGATIVE, link(1, 1), "Небажані ознаки"),
        "4": node("EmptyLatentImage", width=512, height=512, batch_size=1),
        "5": node("KSampler", model=link(1), positive=link(2), negative=link(3),
                  latent_image=link(4), seed=371920, steps=16, cfg=6.5,
                  sampler_name="euler", scheduler="normal", denoise=1.0),
        "6": node("VAEDecode", samples=link(5), vae=link(1, 2)),
        "7": save(link(6), name),
    }
    if mode == "text":
        return graph
    graph["8"] = image(MASK_SAMPLE if mode == "inpaint" else SAMPLE)
    if mode == "image":
        graph["4"] = node("VAEEncode", pixels=link(8), vae=link(1, 2))
        graph["5"]["inputs"]["denoise"] = 0.55
        return graph
    pixels, mask = link(8), link(8, 1)
    if mode == "outpaint":
        graph["9"] = node("ImagePadForOutpaint", image=link(8), left=128, top=64,
                          right=128, bottom=64, feathering=32)
        pixels, mask = link(9), link(9, 1)
    graph["4"] = node("VAEEncodeForInpaint", pixels=pixels, vae=link(1, 2),
                      mask=mask, grow_mask_by=12)
    graph["10"] = node("ImageCompositeMasked", destination=pixels, source=link(6),
                       x=0, y=0, resize_source=False, mask=mask)
    graph["7"]["inputs"]["images"] = link(10)
    return graph


def flux(name, prompt, *, references=(), width=512, height=512):
    graph = {
        "1": node("UNETLoader", unet_name=FLUX, weight_dtype="default"),
        "2": node("CLIPLoader", clip_name=QWEN, type="flux2", device="default"),
        "3": node("VAELoader", vae_name=FLUX_VAE),
        "4": encode(prompt, link(2), "Промпт"),
        "5": node("EmptyFlux2LatentImage", width=width, height=height, batch_size=1),
        "6": node("Flux2Scheduler", steps=4, width=width, height=height),
        "7": node("RandomNoise", noise_seed=162783),
        "8": node("KSamplerSelect", sampler_name="euler"),
        "9": node("BasicGuider", model=link(1), conditioning=link(4)),
        "10": node("SamplerCustomAdvanced", noise=link(7), guider=link(9),
                   sampler=link(8), sigmas=link(6), latent_image=link(5)),
        "11": node("VAEDecode", samples=link(10), vae=link(3)),
        "12": save(link(11), name),
    }
    for index, filename in enumerate(references):
        load_id = 13 + index * 4
        previous = graph["9"]["inputs"]["conditioning"]
        graph[str(load_id)] = image(filename)
        graph[str(load_id + 1)] = node(
            "ImageScaleToTotalPixels", image=link(load_id),
            upscale_method="lanczos", megapixels=0.25, resolution_steps=16,
        )
        graph[str(load_id + 2)] = node("VAEEncode", pixels=link(load_id + 1), vae=link(3))
        graph[str(load_id + 3)] = node(
            "ReferenceLatent", conditioning=previous, latent=link(load_id + 2)
        )
        graph["9"]["inputs"]["conditioning"] = link(load_id + 3)
    return graph


def wan(name, prompt, *, reference=False):
    graph = {
        "1": node("UNETLoader", unet_name=WAN, weight_dtype="default"),
        "2": node("CLIPLoader", clip_name=UMT5, type="wan", device="default"),
        "3": node("VAELoader", vae_name=WAN_VAE),
        "4": encode(prompt, link(2), "Промпт"),
        "5": encode("low quality, abrupt cuts, watermark, flicker, distortion", link(2)),
        "6": node("Wan22ImageToVideoLatent", vae=link(3), width=512, height=320,
                  length=33, batch_size=1),
        "7": node("ModelSamplingSD3", model=link(1), shift=8.0),
        "8": node("KSampler", model=link(7), positive=link(4), negative=link(5),
                  latent_image=link(6), seed=629824, steps=20, cfg=5.0,
                  sampler_name="uni_pc", scheduler="simple", denoise=1.0),
        "9": node("VAEDecode", samples=link(8), vae=link(3)),
        "10": node("CreateVideo", images=link(9), fps=16.0),
        "11": node("SaveVideo", video=link(10), filename_prefix=f"studio/{name}",
                   format="mp4", **{"format.codec": "h264"}),
    }
    if reference:
        graph["12"] = image()
        graph["6"]["inputs"]["start_image"] = link(12)
    return graph


def build_graphs():
    pose = (
        "Move the same robot into a friendly wave, right hand raised above its shoulder "
        "and the other arm at its side. Keep both boots visible, the exact same yellow "
        "head shape, amber headlamp, blue eyes, red scarf and teal belt. Keep the lavender background."
    )
    return {
        "dreamshaper-text-to-image": dreamshaper(
            "dreamshaper-text-to-image",
            "A blue ceramic teapot on a light grey plinth, product photography, soft studio light",
        ),
        "image-to-image": dreamshaper("image-to-image", "A blue ceramic teapot on a sage green desk", "image"),
        "inpainting": dreamshaper("inpainting", "A small orange enamel star on the teapot", "inpaint"),
        "outpainting": dreamshaper("outpainting", "A teapot on a plinth with a wider bright studio backdrop", "outpaint"),
        "flux-text-to-image": flux(
            "flux-text-to-image",
            "A blue ceramic teapot with a round handle on a light grey plinth, soft product photography",
        ),
        "image-edit": flux(
            "image-edit", "Change the teapot from blue to warm orange. Preserve its shape, background and lighting.",
            references=(SAMPLE,),
        ),
        "multi-reference-edit": flux(
            "multi-reference-edit",
            "Composite the yellow full-body robot from the first image onto the light grey rectangular "
            "display plinth from the second image. Use the plain warm beige studio background in the second image. "
            "Replace the teapot completely with the robot. Keep the red scarf, teal belt and blue eyes.",
            references=(CHARACTER_SAMPLE, PLINTH_SAMPLE),
        ),
        "full-body-character": flux("full-body-character", CHARACTER, width=448, height=640),
        "character-pose": flux("character-pose", pose, references=(CHARACTER_SAMPLE,), width=448, height=640),
        "image-to-video": wan(
            "image-to-video",
            "A steady slow camera push toward the exact matte blue ceramic teapot from the reference, "
            "on its original light gray rectangular plinth against a smooth neutral gray studio background. "
            "The teapot and its lid hold their original shapes throughout. "
            "Soft continuous studio light and clean product photography, with no other objects entering the frame.",
            reference=True,
        ),
        "text-to-video": wan(
            "text-to-video",
            "A blue ceramic teapot slowly rotates on a grey studio plinth, warm softbox reflection, locked camera.",
        ),
        "upscale": {
            "1": image(),
            "2": node("ImageScaleBy", image=link(1), upscale_method="lanczos", scale_by=2.0),
            "3": save(link(2), "upscale"),
        },
    }

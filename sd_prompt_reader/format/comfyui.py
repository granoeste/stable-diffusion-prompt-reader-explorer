__author__ = "receyuki"
__filename__ = "comfyui.py"
__copyright__ = "Copyright 2023"
__email__ = "receyuki@gmail.com"

import json

from ..format.base_format import BaseFormat
from ..utility import remove_quotes, merge_dict


class ComfyUI(BaseFormat):
    # comfyui node types
    KSAMPLER_TYPES = ["KSampler", "KSamplerAdvanced", "KSampler (Efficient)"]
    VAE_ENCODE_TYPE = ["VAEEncode", "VAEEncodeForInpaint"]
    CHECKPOINT_LOADER_TYPE = [
        "CheckpointLoader",
        "CheckpointLoaderSimple",
        "unCLIPCheckpointLoader",
        "Checkpoint Loader (Simple)",
    ]
    CLIP_TEXT_ENCODE_TYPE = [
        "CLIPTextEncode",
        "CLIPTextEncodeSDXL",
        "CLIPTextEncodeSDXLRefiner",
    ]
    SAVE_IMAGE_TYPE = ["SaveImage", "Image Save", "SDPromptSaver"]
    UNET_LOADER_TYPE = ["UNETLoader", "UnetLoaderGGUF"]
    CUSTOM_SAMPLER_TYPE = ["SamplerCustomAdvanced"]
    # input keys holding prompt text in custom text encoders / primitive nodes
    TEXT_INPUT_KEYS = ["text", "prompt"]
    # "source": pass-through nodes such as PreviewAny
    PRIMITIVE_TEXT_KEYS = ["value", "text", "string", "prompt", "source"]
    # string nodes whose output must be computed rather than passed through
    SWITCH_TYPE = ["ComfySwitchNode"]
    STRING_REPLACE_TYPE = ["StringReplace"]
    # dual-output encoders (e.g. TextEncodeQwenImage21) emit negative on slot 1
    NEGATIVE_TEXT_KEY = "negative_prompt"

    SETTING_KEY = [
        "ckpt_name",
        "sampler_name",
        "",
        "cfg",
        "steps",
        "",
    ]

    def __init__(
        self, info: dict = None, raw: str = "", width: int = None, height: int = None
    ):
        super().__init__(info, raw, width, height)
        self._prompt = ""
        self._workflow = ""

    def parse(self):
        try:
            self._process()
        except Exception as e:
            self._logger.error(e)
            self._status = self.Status.COMFYUI_ERROR
            self._positive = ""
            self._negative = ""
            self._positive_sdxl = {}
            self._negative_sdxl = {}
            self._setting = ""
            self._parameter = dict.fromkeys(BaseFormat.PARAMETER_KEY, "")
            self._is_sdxl = False
            self._raw = "\n".join([self._prompt, self._workflow])
            return self._status
        else:
            self._status = self.Status.READ_SUCCESS
            return self._status

    def _process(self):
        self._comfy_png()

    def _comfy_png(self):
        self._prompt = self._info.get("prompt", "")
        self._workflow = self._info.get("workflow", "")
        prompt_json = json.loads(str(self._prompt))

        # find end node of each flow
        end_nodes = list(
            filter(
                lambda item: item[-1].get("class_type")
                in ["SaveImage"]
                + ComfyUI.KSAMPLER_TYPES
                + ComfyUI.CUSTOM_SAMPLER_TYPE,
                prompt_json.items(),
            )
        )
        longest_flow = {}
        longest_nodes = []
        longest_flow_len = 0

        # traverse each flow from the end
        for end_node in end_nodes:
            flow, nodes = self._comfy_traverse(prompt_json, str(end_node[0]))
            if len(nodes) > longest_flow_len:
                longest_flow = flow
                longest_nodes = nodes
                longest_flow_len = len(nodes)

        if not self._is_sdxl:
            self._raw = "\n".join(
                [
                    self._positive.strip(),
                    self._negative.strip(),
                ]
            ).strip()
        else:
            sdxl_keys = ["Clip G", "Clip L", "Refiner"]
            self._raw = "\n".join(
                [
                    self._positive_sdxl.get(key).strip()
                    for key in sdxl_keys
                    if self._positive_sdxl.get(key)
                ]
                + [
                    self._negative_sdxl.get(key).strip()
                    for key in sdxl_keys
                    if self._negative_sdxl.get(key)
                ]
            )
        self._raw += "\n" + str(self._prompt)
        if self._workflow:
            self._raw += "\n" + str(self._workflow)

        add_noise = (
            f"Add noise: {remove_quotes(longest_flow.get('add_noise'))}"
            if longest_flow.get("add_noise")
            else ""
        )

        seed = (
            f"Seed: {longest_flow.get('seed')}"
            if longest_flow.get("seed")
            else f"Noise seed: {longest_flow.get('noise_seed')}"
        )

        start_at_step = (
            f"Start at step: {longest_flow.get('start_at_step')}"
            if longest_flow.get("start_at_step")
            else ""
        )

        end_at_step = (
            f"End at step: {longest_flow.get('end_at_step')}"
            if longest_flow.get("end_at_step")
            else ""
        )

        return_with_left_over_noise = (
            f"Return with left over noise: {longest_flow.get('return_with_left_over_noise')}"
            if longest_flow.get("return_with_left_over_noise")
            else ""
        )

        denoise = (
            f"Denoise: {longest_flow.get('denoise')}"
            if longest_flow.get("denoise")
            else ""
        )

        upscale_method = (
            f"Upscale method: {remove_quotes(longest_flow.get('upscale_method'))}"
            if longest_flow.get("upscale_method")
            else ""
        )

        upscaler = (
            f"Upscaler: {remove_quotes(longest_flow.get('upscaler'))}"
            if longest_flow.get("upscaler")
            else ""
        )

        self._setting = ", ".join(
            list(
                filter(
                    lambda item: item != "",
                    [
                        f"Steps: {longest_flow.get('steps')}",
                        f"Sampler: {remove_quotes(longest_flow.get('sampler_name'))}",
                        f"CFG scale: {longest_flow.get('cfg')}",
                        add_noise,
                        seed,
                        f"Size: {self._width}x{self._height}",
                        f"Model: {remove_quotes(longest_flow.get('ckpt_name'))}",
                        f"Scheduler: {remove_quotes(longest_flow.get('scheduler'))}",
                        start_at_step,
                        end_at_step,
                        return_with_left_over_noise,
                        denoise,
                        upscale_method,
                        upscaler,
                    ],
                )
            )
        )

        for p, s in zip(super().PARAMETER_KEY, ComfyUI.SETTING_KEY):
            match p:
                case k if k in ("model", "sampler"):
                    self._parameter[p] = str(remove_quotes(longest_flow.get(s)))
                case "seed":
                    self._parameter[p] = (
                        str(longest_flow.get("seed"))
                        if longest_flow.get("seed")
                        else str(longest_flow.get("noise_seed"))
                    )
                case "size":
                    self._parameter["size"] = str(self._width) + "x" + str(self._height)
                case _:
                    self._parameter[p] = str(longest_flow.get(s))

        if self._is_sdxl:
            if not self._positive and self.positive_sdxl:
                self._positive = self.merge_clip(self.positive_sdxl)
            if not self._negative and self.negative_sdxl:
                self._negative = self.merge_clip(self.negative_sdxl)
            empty_prompt = (0 if self._positive_sdxl else 1) + (
                0 if self._negative_sdxl else 1
            )
        else:
            empty_prompt = (0 if self._positive else 1) + (0 if self._negative else 1)

        empty_param = sum(1 for x in self._parameter.values() if x == "None")

        if empty_prompt + empty_param > (6 + 2) / 2 or empty_prompt == 2:
            raise ValueError("More than half of the parameters cannot be parsed")

    @staticmethod
    def merge_clip(data: dict):
        clip_g = data.get("Clip G").strip(" ,")
        clip_l = data.get("Clip L").strip(" ,")

        if clip_g == clip_l:
            return clip_g
        else:
            return ",\n".join([clip_g, clip_l])

    def _comfy_traverse(self, prompt, end_node):
        flow = {}
        node = [end_node]
        inputs = {}
        try:
            inputs = prompt[end_node]["inputs"]
        except:
            print("node error")
            return flow, node
        match prompt[end_node]["class_type"]:
            case node_type if node_type in ComfyUI.SAVE_IMAGE_TYPE:
                try:
                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["images"][0]
                    )
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI SaveImage error")
            case node_type if node_type in ComfyUI.KSAMPLER_TYPES:
                try:
                    seed = None
                    flow = inputs
                    last_flow1, last_node1, last_flow2, last_node2 = {}, [], {}, []
                    for key, value in inputs.items():
                        match key:
                            case "model":
                                traverse_result = self._comfy_traverse(prompt, value[0])
                                if isinstance(traverse_result, tuple):
                                    last_flow1, last_node1 = traverse_result
                                elif isinstance(traverse_result, dict):
                                    flow.update({key: traverse_result.get("ckpt_name")})
                            case "latent_image":
                                # may link to a text encoder's latent output
                                # (e.g. MiniMaxH3ImageConditioning slot 1)
                                last_flow2, last_node2 = self._traverse_flow(
                                    prompt, value
                                )
                            case prompt_key if prompt_key in ("positive", "negative"):
                                self._apply_conditioning(
                                    self._traverse_conditioning(prompt, value),
                                    prompt_key,
                                )
                            case key_name if key_name in ("seed", "noise_seed"):
                                # handle "CR Seed"
                                if isinstance(value, list):
                                    traverse_result = self._comfy_traverse(
                                        prompt, value[0]
                                    )
                                    if isinstance(traverse_result, dict):
                                        seed = {key_name: traverse_result.get("seed")}
                                    else:
                                        seed = {key_name: traverse_result}
                                if seed:
                                    flow.update(seed)
                            case _ as key_name:
                                if isinstance(value, list):
                                    traverse_result = self._comfy_traverse(
                                        prompt, value[0]
                                    )
                                    if isinstance(traverse_result, dict):
                                        flow.update(
                                            {key_name: traverse_result.get(key_name)}
                                        )

                    flow = merge_dict(flow, last_flow1)
                    flow = merge_dict(flow, last_flow2)
                    node += last_node1 + last_node2
                except:
                    print("comfyUI KSampler error")
            case node_type if node_type in ComfyUI.CUSTOM_SAMPLER_TYPE:
                try:
                    flow, node = self._traverse_custom_sampler(prompt, inputs, node)
                except Exception:
                    print("comfyUI SamplerCustomAdvanced error")
            case node_type if node_type in ComfyUI.CLIP_TEXT_ENCODE_TYPE:
                try:
                    match node_type:
                        case "CLIPTextEncode":
                            # SDXLPromptStyler & SDPromptReader
                            if isinstance(inputs["text"], list):
                                text = int(inputs["text"][0])
                                traverse_result = self._comfy_traverse(
                                    prompt, str(text)
                                )
                                if isinstance(traverse_result, tuple):
                                    self._positive = traverse_result[0]
                                    self._negative = traverse_result[1]
                                elif isinstance(traverse_result, dict):
                                    return traverse_result
                                return
                            elif isinstance(inputs["text"], str):
                                return inputs.get("text")
                        case "CLIPTextEncodeSDXL":
                            # SDXLPromptStyler
                            self._is_sdxl = True
                            if isinstance(inputs["text_g"], list):
                                text_g = int(inputs["text_g"][0])
                                text_l = int(inputs["text_l"][0])
                                prompt_styler_g = self._comfy_traverse(
                                    prompt, str(text_g)
                                )
                                prompt_styler_l = self._comfy_traverse(
                                    prompt, str(text_l)
                                )
                                self._positive_sdxl["Clip G"] = prompt_styler_g[0]
                                self._positive_sdxl["Clip L"] = prompt_styler_l[0]
                                self._negative_sdxl["Clip G"] = prompt_styler_g[1]
                                self._negative_sdxl["Clip L"] = prompt_styler_l[1]
                                return
                            elif isinstance(inputs["text_g"], str):
                                return {
                                    "Clip G": inputs.get("text_g"),
                                    "Clip L": inputs.get("text_l"),
                                }
                        case "CLIPTextEncodeSDXLRefiner":
                            self._is_sdxl = True
                            if isinstance(inputs["text"], list):
                                # SDXLPromptStyler
                                text = int(inputs["text"][0])
                                prompt_styler = self._comfy_traverse(prompt, str(text))
                                self._positive_sdxl["Refiner"] = prompt_styler[0]
                                self._negative_sdxl["Refiner"] = prompt_styler[1]
                                return
                            elif isinstance(inputs["text"], str):
                                return {"Refiner": inputs.get("text")}
                except:
                    print("comfyUI CLIPText error")
            case "LoraLoader":
                try:
                    flow = inputs
                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["model"][0]
                    )
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI LoraLoader error")
            case node_type if node_type in ComfyUI.CHECKPOINT_LOADER_TYPE:
                try:
                    return inputs, node
                except:
                    print("comfyUI CheckpointLoader error")
            case node_type if node_type in ComfyUI.UNET_LOADER_TYPE:
                return {"ckpt_name": inputs.get("unet_name")}, node
            case node_type if node_type in ComfyUI.VAE_ENCODE_TYPE:
                try:
                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["pixels"][0]
                    )
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI VAE error")
            case "ControlNetApplyAdvanced":
                try:
                    positive = self._comfy_traverse(prompt, inputs["positive"][0])
                    if isinstance(positive, str):
                        self._positive = positive
                    elif isinstance(positive, dict):
                        self._positive_sdxl.update(positive)
                    negative = self._comfy_traverse(prompt, inputs["negative"][0])
                    if isinstance(negative, str):
                        self._negative = negative
                    elif isinstance(negative, dict):
                        self._negative_sdxl.update(negative)

                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["image"][0]
                    )
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI ControlNetApply error")
            case "ImageScale":
                try:
                    flow = inputs
                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["image"][0]
                    )
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI ImageScale error")
            case "UpscaleModelLoader":
                try:
                    return {"upscaler": inputs["model_name"]}
                except:
                    print("comfyUI UpscaleLoader error")
            case "ImageUpscaleWithModel":
                try:
                    flow = inputs
                    last_flow, last_node = self._comfy_traverse(
                        prompt, inputs["image"][0]
                    )
                    model = self._comfy_traverse(prompt, inputs["upscale_model"][0])
                    flow = merge_dict(flow, last_flow)
                    flow = merge_dict(flow, model)
                    node += last_node
                except:
                    print("comfyUI UpscaleModel error")
            case "ConditioningCombine":
                try:
                    last_flow1, last_node1 = self._comfy_traverse(
                        prompt, inputs["conditioning_1"][0]
                    )
                    last_flow2, last_node2 = self._comfy_traverse(
                        prompt, inputs["conditioning_2"][0]
                    )
                    flow = merge_dict(flow, last_flow1)
                    flow = merge_dict(flow, last_flow2)
                    node += last_node1 + last_node2
                except:
                    print("comfyUI ConditioningCombine error")
            # SD Prompt Reader Node
            case "SDPromptReader":
                try:
                    return json.loads(prompt[end_node]["is_changed"][0])
                except:
                    print("comfyUI SDPromptReader error")
            case "SDParameterGenerator":
                try:
                    return inputs
                except:
                    print("comfyUI SDParameterGenerator error")
            # custom nodes
            case "SDXLPromptStyler":
                try:
                    return inputs.get("text_positive"), inputs.get("text_negative")
                except:
                    print("comfyUI SDXLPromptStyler error")
            case "ConditioningZeroOut":
                return ""
            case "CR Seed":
                try:
                    return inputs.get("seed")
                except:
                    print("comfyUI CR Seed error")
            case _:
                try:
                    # custom text encoders, e.g. MiniMaxH3ReferenceToVideo
                    if inputs.get("clip") and (
                        text := self._resolve_text_input(prompt, inputs)
                    ):
                        return text
                    last_flow = {}
                    last_node = []
                    if inputs.get("samples"):
                        last_flow, last_node = self._comfy_traverse(
                            prompt, inputs["samples"][0]
                        )
                    elif inputs.get("image") and isinstance(inputs.get("image"), list):
                        last_flow, last_node = self._comfy_traverse(
                            prompt, inputs["image"][0]
                        )
                    elif inputs.get("model"):
                        last_flow, last_node = self._comfy_traverse(
                            prompt, inputs["model"][0]
                        )
                    elif inputs.get("clip"):
                        last_flow, last_node = self._comfy_traverse(
                            prompt, inputs["clip"][0]
                        )
                    elif inputs.get("samples_from"):
                        last_flow, last_node = self._comfy_traverse(
                            prompt, inputs["samples_from"][0]
                        )
                    elif inputs.get("conditioning"):
                        result = self._comfy_traverse(prompt, inputs["conditioning"][0])
                        if isinstance(result, str):
                            return result
                        elif isinstance(result, list):
                            last_flow, last_node = result
                    flow = merge_dict(flow, last_flow)
                    node += last_node
                except:
                    print("comfyUI bridging node error")
        return flow, node

    def _apply_conditioning(self, result, key: str) -> None:
        """Store a traversed conditioning result as the positive/negative prompt."""
        if isinstance(result, dict):
            if not result.get(key):
                sdxl = self._positive_sdxl if key == "positive" else self._negative_sdxl
                sdxl.update(result)
                return
            result = result[key]
        if isinstance(result, str):
            setattr(self, f"_{key}", result)

    def _traverse_conditioning(self, prompt: dict, link: list):
        """Traverse a conditioning link, honouring the output slot of dual-output encoders."""
        node_id = str(link[0])
        slot = link[1] if len(link) > 1 else 0
        inputs = prompt.get(node_id, {}).get("inputs", {})
        if slot == 1 and inputs.get("clip"):
            text = self._resolve_text(prompt, inputs.get(ComfyUI.NEGATIVE_TEXT_KEY))
            if text is not None:
                return text
        return self._comfy_traverse(prompt, node_id)

    def _traverse_flow(self, prompt: dict, link) -> tuple[dict, list]:
        """Traverse a linked node, keeping only (flow, nodes) results."""
        if not isinstance(link, list):
            return {}, []
        result = self._comfy_traverse(prompt, str(link[0]))
        return result if isinstance(result, tuple) else ({}, [])

    @staticmethod
    def _widget_inputs(prompt: dict, link) -> dict:
        """Return the non-link (widget) inputs of a linked node."""
        if not isinstance(link, list) or str(link[0]) not in prompt:
            return {}
        inputs = prompt[str(link[0])].get("inputs", {})
        return {k: v for k, v in inputs.items() if not isinstance(v, list)}

    def _traverse_custom_sampler(
        self, prompt: dict, inputs: dict, node: list
    ) -> tuple[dict, list]:
        """SamplerCustomAdvanced: settings live in its noise/sampler/sigmas/guider nodes."""
        flow = {}
        for key in ("noise", "sampler", "sigmas", "guider"):
            flow = merge_dict(flow, self._widget_inputs(prompt, inputs.get(key)))

        guider_link = inputs.get("guider")
        guider = prompt[str(guider_link[0])].get("inputs", {}) if guider_link else {}
        positive = (
            guider.get("positive") or guider.get("conditioning") or guider.get("cond1")
        )
        if positive:
            self._apply_conditioning(
                self._traverse_conditioning(prompt, positive), "positive"
            )
        if negative := guider.get("negative"):
            self._apply_conditioning(
                self._traverse_conditioning(prompt, negative), "negative"
            )

        model_flow, model_node = self._traverse_flow(prompt, guider.get("model"))
        latent_flow, latent_node = self._traverse_flow(
            prompt, inputs.get("latent_image")
        )
        flow = merge_dict(flow, model_flow)
        flow = merge_dict(flow, latent_flow)
        return flow, node + model_node + latent_node

    def _resolve_text_input(self, prompt: dict, inputs: dict) -> str | None:
        for key in ComfyUI.TEXT_INPUT_KEYS:
            if (text := self._resolve_text(prompt, inputs.get(key))) is not None:
                return text
        return None

    def _resolve_text(self, prompt: dict, value) -> str | None:
        """Resolve a text input, following links into primitive string nodes."""
        if isinstance(value, str):
            return value
        if not (isinstance(value, list) and value and str(value[0]) in prompt):
            return None
        node = prompt[str(value[0])]
        node_inputs = node.get("inputs", {})
        match node.get("class_type"):
            case node_type if node_type in ComfyUI.SWITCH_TYPE:
                switch = self._resolve_bool(prompt, node_inputs.get("switch"))
                if switch is None:
                    return None
                branch = "on_true" if switch else "on_false"
                return self._resolve_text(prompt, node_inputs.get(branch))
            case node_type if node_type in ComfyUI.STRING_REPLACE_TYPE:
                parts = [
                    self._resolve_text(prompt, node_inputs.get(key))
                    for key in ("string", "find", "replace")
                ]
                if None in parts:
                    return None
                string, find, replace = parts
                return string.replace(find, replace)
        for key in ComfyUI.PRIMITIVE_TEXT_KEYS:
            if (text := self._resolve_text(prompt, node_inputs.get(key))) is not None:
                return text
        return None

    def _resolve_bool(self, prompt: dict, value) -> bool | None:
        """Resolve a boolean input, following links into primitive boolean nodes."""
        if isinstance(value, bool):
            return value
        if isinstance(value, list) and value and str(value[0]) in prompt:
            node_inputs = prompt[str(value[0])].get("inputs", {})
            return self._resolve_bool(prompt, node_inputs.get("value"))
        return None

__author__ = "receyuki"
__filename__ = "app.py"
__copyright__ = "Copyright 2023"
__email__ = "receyuki@gmail.com"

import platform
import sys
import os
from pathlib import Path
from tkinter import PhotoImage, Menu

import pyperclip as pyperclip
from CTkToolTip import *
from PIL import Image
from customtkinter import (
    ScalingTracker,
    CTkFrame,
    ThemeManager,
    filedialog,
    CTkOptionMenu,
    set_default_color_theme,
)
from tkinterdnd2 import DND_FILES

from .button import *
from .constants import *
from .ctkdnd import Tk
from .image_data_reader import ImageDataReader
from .parameter_viewer import ParameterViewer
from .prompt_viewer import PromptViewer
from .status_bar import StatusBar
from .textbox import STkTextbox
from .update_checker import UpdateChecker
from .utility import load_icon, load_icon_single, get_images
from .__version__ import VERSION
from .logger import Logger


class App(Tk):
    def __init__(self):
        super().__init__()

        logger = Logger("SD_Prompt_Reader.App")
        Logger.configure_global_logger("INFO")
        self.title("SD Prompt Reader")
        self.geometry("1280x600")
        self.info_font = CTkFont()
        self.scaling = ScalingTracker.get_window_dpi_scaling(self)
        set_default_color_theme(COLOR_THEME)

        # remove menubar on macos
        empty_menubar = Menu(self)
        self.config(menu=empty_menubar)

        # load icon images
        self.drop_image = CTkImage(Image.open(DROP_FILE), size=(48, 48))
        self.clipboard_image = load_icon(COPY_FILE_L, (24, 24))
        self.clipboard_image_s = load_icon(COPY_FILE_S, (20, 20))
        self.clear_image = load_icon(CLEAR_FILE, (24, 24))
        self.document_image = load_icon(DOCUMENT_FILE, (24, 24))
        self.edit_image = load_icon(EDIT_FILE, (24, 24))
        self.edit_off_image = load_icon(EDIT_OFF_FILE, (24, 24))
        self.save_image = load_icon(SAVE_FILE, (24, 24))
        self.expand_image = load_icon(EXPAND_FILE, (12, 24))
        self.sort_image = load_icon(SORT_FILE, (20, 20))
        self.view_image = load_icon(LIGHTBULB_FILE, (20, 20))
        self.arrow_down_image = load_icon_single(KEYBOARD_ARROW_DOWN_FILE, (24, 24))
        self.arrow_right_image = load_icon_single(KEYBOARD_ARROW_RIGHT_FILE, (24, 24))
        self.icon_image = CTkImage(Image.open(ICON_FILE), size=(100, 100))
        self.icon_cube_image = CTkImage(Image.open(ICON_CUBE_FILE), size=(100, 100))

        # Temporarily commented out due to PhotoImage PNG loading issue on macOS
        # self.icon_image_pi = PhotoImage(file=ICON_FILE)
        # self.iconphoto(False, self.icon_image_pi)
        if platform.system() == "Windows":
            self.iconbitmap(ICO_FILE)

        # configure layout
        self.rowconfigure(tuple(range(4)), weight=1)
        self.rowconfigure(3, weight=0)  # Function buttons row - fixed height at bottom
        self.columnconfigure(tuple(range(7)), weight=1)
        self.columnconfigure(0, weight=6)

        # image display container
        self.image_container = CTkFrame(self)
        self.image_container.grid(
            row=0, column=0, rowspan=4, sticky="news", padx=20, pady=20
        )
        self.image_container.rowconfigure(0, weight=1)
        self.image_container.columnconfigure(1, weight=1)

        # Main image display (column 1, so file list can be on the left at column 0)
        self.image_frame = CTkFrame(self.image_container)
        self.image_frame.grid(row=0, column=1, sticky="news")

        self.image_label = CTkLabel(
            self.image_frame,
            width=560,
            text="\n" + VERSION + "\n\n" + MESSAGE["drop"][0],
            image=self.icon_cube_image,
            compound="top",
            text_color=ACCESSIBLE_GRAY,
        )
        self.image_label.pack(fill="both", expand=True)
        self.image_label.bind(
            "<Button-1>",
            lambda e: self.display_info(self.select_image(), is_selected=True),
        )

        # File list frame (initially hidden)
        self.file_list_frame = CTkFrame(self.image_container, width=200)
        self.file_list_visible = False

        # File list scrollable frame
        from customtkinter import CTkScrollableFrame
        self.file_list_scroll = CTkScrollableFrame(
            self.file_list_frame,
            width=180,
            fg_color="transparent",
            scrollbar_button_color=("gray55", "gray41"),
            scrollbar_button_hover_color=("gray40", "gray53")
        )
        self.file_list_scroll.pack(fill="both", expand=True, padx=5, pady=5)
        # Configure scrollbar to only show when needed
        self.file_list_scroll._scrollbar.grid_remove()  # Hide initially

        self.image = None
        self.image_tk = None
        self.image_data = None
        self.file_path = None
        self.current_dir_images = []
        self.current_image_index = -1
        self.textbox_fg_color = ThemeManager.theme["CTkTextbox"]["fg_color"]
        self.readable = False
        self.negative_prompt_visible = True
        self.setting_visible = True
        self.setting_mode = SettingMode.NORMAL

        # status bar
        self.status_bar = StatusBar(self)
        self.status_bar.status_frame.grid(
            row=3,
            column=6,
            sticky="ew",
            padx=20,
            pady=(0, 20),
            ipadx=STATUS_BAR_IPAD,
            ipady=STATUS_BAR_IPAD,
        )

        # textbox
        self.positive_box = PromptViewer(
            self, self.status_bar, "Prompt", None, self.arrow_down_image, self.arrow_right_image
        )
        self.positive_box.viewer_frame.grid(
            row=0, column=1, columnspan=6, sticky="news", padx=(0, 20), pady=(20, 0)
        )

        self.negative_box = PromptViewer(
            self, self.status_bar, "Negative Prompt",
            self.toggle_negative_prompt,
            self.arrow_down_image,
            self.arrow_right_image
        )
        self.negative_box.viewer_frame.grid(
            row=1, column=1, columnspan=6, sticky="news", padx=(0, 20), pady=(0, 0)
        )

        # Setting box with header
        self.setting_frame = CTkFrame(self, fg_color="transparent")
        self.setting_frame.grid(
            row=2, column=1, columnspan=6, sticky="news", padx=(0, 20), pady=(0, 21)
        )

        # Setting header
        self.setting_header_frame = CTkFrame(self.setting_frame, fg_color="transparent")
        self.setting_header_frame.pack(fill="x")

        # Combined label and icon button (clickable)
        self.button_toggle_setting_header = CTkButton(
            self.setting_header_frame,
            text="Setting",
            image=self.arrow_down_image,
            compound="right",  # Icon on the right side of text
            command=self.toggle_setting,
            fg_color="transparent",
            hover_color=("gray86", "gray17"),
            text_color=ACCESSIBLE_GRAY,
            anchor="w",  # Align text to the left
            font=("", 13),
        )
        self.button_toggle_setting_header.pack(side="left", fill="x", expand=True)
        # Keep reference to button for icon updates
        self.button_toggle_setting_icon = self.button_toggle_setting_header

        # Setting content frame
        self.setting_content_frame = CTkFrame(self.setting_frame, fg_color="transparent")
        self.setting_content_frame.pack(fill="both", expand=True)

        # Normal mode setting box
        self.setting_box = STkTextbox(self.setting_content_frame, wrap="word", height=80)
        self.setting_box.pack(fill="both", expand=True)
        self.setting_box.text = "Setting"

        # Simple mode setting box (also inside setting_content_frame)
        self.setting_box_simple = CTkFrame(
            self.setting_content_frame, height=80, fg_color=self.textbox_fg_color
        )
        self.setting_box_parameter = ParameterViewer(
            self.setting_box_simple, self.status_bar
        )
        self.setting_box_parameter.setting_box_parameter.pack(side="left", padx=5)

        # setting box
        self.button_setting_frame = CTkFrame(self.setting_box, fg_color="transparent")
        self.button_setting_frame.grid(row=0, column=1, padx=(20, 10), pady=(5, 0))
        self.button_copy_setting = STkButton(
            self.button_setting_frame,
            width=BUTTON_WIDTH_S,
            height=BUTTON_HEIGHT_S,
            image=self.clipboard_image_s,
            text="",
            command=lambda: self.copy_to_clipboard(self.setting_box.ctext),
        )
        self.button_copy_setting.pack(side="top", pady=(0, 10))
        self.button_copy_setting_tooltip = CTkToolTip(
            self.button_copy_setting,
            delay=TOOLTIP_DELAY,
            message=TOOLTIP["copy_setting"],
        )
        self.button_view_setting = STkButton(
            self.button_setting_frame,
            width=BUTTON_WIDTH_S,
            height=BUTTON_HEIGHT_S,
            image=self.view_image,
            text="",
            command=lambda: self.setting_mode_switch(),
            mode=SettingMode.NORMAL,
        )
        self.button_view_setting.pack(side="top")
        self.button_view_setting_tooltip = CTkToolTip(
            self.button_view_setting,
            delay=TOOLTIP_DELAY,
            message=TOOLTIP["view_setting"],
        )

        # setting box simple mode
        self.button_setting_frame_simple = CTkFrame(
            self.setting_box_simple, fg_color="transparent"
        )
        self.button_setting_frame_simple.pack(side="right", padx=(20, 10), pady=5)
        self.button_copy_setting_simple = STkButton(
            self.button_setting_frame_simple,
            width=BUTTON_WIDTH_S,
            height=BUTTON_HEIGHT_S,
            image=self.clipboard_image_s,
            text="",
            command=lambda: self.copy_to_clipboard(self.image_data.setting),
        )
        self.button_copy_setting_simple.pack(side="top", pady=(0, 10))
        self.button_copy_setting_simple_tooltip = CTkToolTip(
            self.button_copy_setting_simple,
            delay=TOOLTIP_DELAY,
            message=TOOLTIP["copy_setting"],
        )
        self.button_view_setting_simple = STkButton(
            self.button_setting_frame_simple,
            width=BUTTON_WIDTH_S,
            height=BUTTON_HEIGHT_S,
            image=self.view_image,
            text="",
            command=lambda: self.setting_mode_switch(),
        )
        self.button_view_setting_simple.switch_on()
        self.button_view_setting_simple.pack(side="top")
        self.button_view_setting_simple_tooltip = CTkToolTip(
            self.button_view_setting_simple,
            delay=TOOLTIP_DELAY,
            message=TOOLTIP["view_setting"],
        )

        # function buttons container
        self.function_buttons_container = CTkFrame(self, fg_color="transparent")
        self.function_buttons_container.grid(
            row=3, column=1, columnspan=5, sticky="s", pady=(0, 20), padx=(0, 20)
        )

        # edit
        self.button_edit_frame = CTkFrame(self.function_buttons_container, fg_color="transparent")
        self.button_edit_frame.pack(side="left", padx=(0, 20))

        self.button_edit = STkButton(
            self.button_edit_frame,
            width=BUTTON_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            image=self.edit_image,
            text="",
            font=self.info_font,
            command=lambda: self.edit_mode_switch(),
            mode=EditMode.OFF,
        )
        self.button_edit.pack(side="top")
        self.button_edit_label = CTkLabel(
            self.button_edit_frame,
            width=BUTTON_WIDTH_L,
            height=LABEL_HEIGHT,
            text="Edit",
            font=self.info_font,
        )
        self.button_edit_label.pack(side="bottom")
        self.button_edit.label = self.button_edit_label
        self.button_edit_tooltip = CTkToolTip(
            self.button_edit, delay=TOOLTIP_DELAY, message=TOOLTIP["edit"]
        )

        # save
        self.button_save_frame = CTkFrame(self.function_buttons_container, fg_color="transparent")
        self.button_save_frame.pack(side="left", padx=(0, 20))
        self.button_save = STkButton(
            self.button_save_frame,
            width=BUTTON_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            image=self.save_image,
            text="",
            font=self.info_font,
            command=lambda: self.save_data(),
        )
        self.button_save.grid(row=0, column=0)
        self.button_save_option = CTkOptionMenu(
            self.button_save_frame,
            font=self.info_font,
            dynamic_resizing=False,
            values=["select directory", "overwrite the original image"],
            command=self.save_data,
        )
        self.button_save_option_arrow = STkButton(
            self.button_save_frame,
            width=ARROW_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            text="",
            image=self.expand_image,
            command=lambda: self.option_open(self.button_save, self.button_save_option),
        )
        self.button_save_option_arrow.grid(row=0, column=1)
        self.button_save_label = CTkLabel(
            self.button_save_frame,
            width=BUTTON_WIDTH_L,
            height=LABEL_HEIGHT,
            text="Save",
            font=self.info_font,
        )
        self.button_save_label.grid(row=1, column=0, rowspan=2)
        self.button_save.label = self.button_save_label
        self.button_save.arrow = self.button_save_option_arrow
        self.button_save_tooltip = CTkToolTip(
            self.button_save, delay=TOOLTIP_DELAY, message=TOOLTIP["save"]
        )

        # remove
        self.button_remove_frame = CTkFrame(self.function_buttons_container, fg_color="transparent")
        self.button_remove_frame.pack(side="left", padx=(0, 20))
        self.button_remove = STkButton(
            self.button_remove_frame,
            width=BUTTON_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            image=self.clear_image,
            text="",
            font=self.info_font,
            command=lambda: self.remove_data(),
        )
        self.button_remove.grid(row=0, column=0)
        self.button_remove_option = CTkOptionMenu(
            self.button_remove_frame,
            font=self.info_font,
            dynamic_resizing=False,
            values=["select directory", "overwrite the original image"],
            command=self.remove_data,
        )
        self.button_remove_option_arrow = STkButton(
            self.button_remove_frame,
            width=ARROW_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            text="",
            image=self.expand_image,
            command=lambda: self.option_open(
                self.button_remove, self.button_remove_option
            ),
        )
        self.button_remove_option_arrow.grid(row=0, column=1)
        self.button_remove_label = CTkLabel(
            self.button_remove_frame,
            width=BUTTON_WIDTH_L,
            height=LABEL_HEIGHT,
            text="Clear",
            font=self.info_font,
        )
        self.button_remove_label.grid(row=1, column=0, rowspan=2)
        self.button_remove.label = self.button_remove_label
        self.button_remove.arrow = self.button_remove_option_arrow
        self.button_remove_tooltip = CTkToolTip(
            self.button_remove, delay=TOOLTIP_DELAY, message=TOOLTIP["clear"]
        )

        # export
        self.button_export_frame = CTkFrame(self.function_buttons_container, fg_color="transparent")
        self.button_export_frame.pack(side="left", padx=(0, 20))
        self.button_export = STkButton(
            self.button_export_frame,
            width=BUTTON_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            image=self.document_image,
            text="",
            font=self.info_font,
            command=lambda: self.export_txt(),
        )
        self.button_export.grid(row=0, column=0)
        self.button_export_option = CTkOptionMenu(
            self,
            font=self.info_font,
            dynamic_resizing=False,
            values=["select directory"],
            command=self.export_txt,
        )
        self.button_export_option_arrow = STkButton(
            self.button_export_frame,
            width=ARROW_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            text="",
            image=self.expand_image,
            command=lambda: self.option_open(
                self.button_export, self.button_export_option
            ),
        )
        self.button_export_option_arrow.grid(row=0, column=1)
        self.button_export_label = CTkLabel(
            self.button_export_frame,
            width=BUTTON_WIDTH_L,
            height=LABEL_HEIGHT,
            text="Export",
            font=self.info_font,
        )
        self.button_export_label.grid(row=1, column=0, rowspan=2)
        self.button_export.label = self.button_export_label
        self.button_export.arrow = self.button_export_option_arrow
        self.button_export_tooltip = CTkToolTip(
            self.button_export, delay=TOOLTIP_DELAY, message=TOOLTIP["export"]
        )

        # copy
        self.button_copy_raw_frame = CTkFrame(self.function_buttons_container, fg_color="transparent")
        self.button_copy_raw_frame.pack(side="left")
        self.button_raw = STkButton(
            self.button_copy_raw_frame,
            width=BUTTON_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            image=self.clipboard_image,
            text="",
            font=self.info_font,
            command=lambda: self.copy_to_clipboard(self.image_data.raw),
        )
        self.button_raw.grid(row=0, column=0)
        self.button_raw_option = CTkOptionMenu(
            self,
            font=self.info_font,
            dynamic_resizing=False,
            values=["single line prompt"],
            command=self.copy_raw,
        )
        self.button_raw_option_arrow = STkButton(
            self.button_copy_raw_frame,
            width=ARROW_WIDTH_L,
            height=BUTTON_HEIGHT_L,
            text="",
            image=self.expand_image,
            command=lambda: self.option_open(self.button_raw, self.button_raw_option),
        )
        self.button_raw_option_arrow.grid(row=0, column=1)
        self.button_raw_label = CTkLabel(
            self.button_copy_raw_frame,
            width=BUTTON_WIDTH_L,
            height=LABEL_HEIGHT,
            text="Copy",
            font=self.info_font,
        )
        self.button_raw_label.grid(row=1, column=0, rowspan=2)
        self.button_raw.label = self.button_raw_label
        self.button_raw.arrow = self.button_raw_option_arrow
        self.button_raw_tooltip = CTkToolTip(
            self.button_raw, delay=TOOLTIP_DELAY, message=TOOLTIP["copy_raw"]
        )

        # text boxes and buttons
        self.boxes = [self.positive_box, self.negative_box, self.setting_box]

        # general button list
        self.function_buttons = [
            self.button_copy_setting,
            self.button_view_setting,
            self.button_copy_setting_simple,
            self.button_raw,
            self.button_remove,
            self.button_export,
            self.button_remove,
        ]

        # button list for edit mode
        self.non_edit_buttons = [
            self.button_view_setting,
            self.button_export,
            self.button_raw,
        ]

        self.edit_buttons = [
            self.button_copy_setting,
            self.button_remove,
            self.button_edit,
        ]

        for button in self.function_buttons:
            button.disable()
        self.positive_box.all_off()
        self.negative_box.all_off()
        self.button_save.disable()
        self.button_edit.disable()
        self.file_path = None

        # bind dnd and resize
        self.drop_target_register(DND_FILES)
        self.dnd_bind("<<Drop>>", self.display_info)
        self.bind("<Configure>", self.resize_image)
        self.bind("<space>", self.open_next_file)
        self.bind("<Left>", self.open_previous_file)
        self.bind("<Right>", self.open_next_file)
        
        # bind mouse wheel for file navigation
        # Windows and Linux
        self.bind("<MouseWheel>", self._on_mouse_wheel)
        # macOS
        self.bind("<Button-4>", lambda e: self.open_previous_file())
        self.bind("<Button-5>", lambda e: self.open_next_file())

        # update checker
        self.update_checker = UpdateChecker(self.status_bar)

        # open with in windows
        if len(sys.argv) > 1:
            self.display_info(sys.argv[1], is_selected=True)
        # open with in macOS
        self.createcommand("::tk::mac::OpenDocument", self.open_document_handler)

    def open_document_handler(self, *args):
        self.display_info(args[0], is_selected=True)

    def open_next_file(self, event=None):
        if not self.file_path:
            return

        directory = self.file_path.parent
        files = sorted([f for f in os.listdir(directory) if f.lower().endswith(tuple(SUPPORTED_FORMATS))], key=lambda x: x.lower())

        if not files:
            return

        try:
            current_index = files.index(self.file_path.name)
            next_index = (current_index + 1) % len(files)
            next_file = directory / files[next_index]
            self.display_info(str(next_file), is_selected=True)
        except ValueError:
            # current file not in directory listing, open first file
            next_file = directory / files[0]
            self.display_info(str(next_file), is_selected=True)

    def open_previous_file(self, event=None):
        if not self.file_path:
            return

        directory = self.file_path.parent
        files = sorted([f for f in os.listdir(directory) if f.lower().endswith(tuple(SUPPORTED_FORMATS))], key=lambda x: x.lower())

        if not files:
            return

        try:
            current_index = files.index(self.file_path.name)
            prev_index = (current_index - 1 + len(files)) % len(files)
            prev_file = directory / files[prev_index]
            self.display_info(str(prev_file), is_selected=True)
        except ValueError:
            # current file not in directory listing, open last file
            prev_file = directory / files[-1]
            self.display_info(str(prev_file), is_selected=True)

    def _on_mouse_wheel(self, event):
        """Handle mouse wheel events for file navigation (Windows/Linux)"""
        if event.delta > 0:
            # Scroll up - previous file
            self.open_previous_file()
        elif event.delta < 0:
            # Scroll down - next file
            self.open_next_file()


    def toggle_file_list(self):
        """Toggle file list visibility"""
        if self.file_list_visible:
            # Hide file list
            self.file_list_frame.grid_forget()
            self.image_container.columnconfigure(0, weight=0)
            self.file_list_visible = False
        else:
            # Show file list on the left (column 0)
            self.file_list_frame.grid(row=0, column=0, sticky="news", padx=(0, 5))
            self.image_container.columnconfigure(0, weight=0, minsize=200)
            self.file_list_visible = True

    def update_file_list(self):
        """Update the file list with images from current directory"""
        if not self.file_path:
            return

        # Get all images in the current directory
        current_dir = self.file_path.parent
        self.current_dir_images = sorted(get_images(current_dir))

        # Find current image index
        try:
            self.current_image_index = self.current_dir_images.index(self.file_path)
        except ValueError:
            self.current_image_index = -1

        # Clear existing file list
        for widget in self.file_list_scroll.winfo_children():
            widget.destroy()

        # Add files to list
        for idx, img_path in enumerate(self.current_dir_images):
            is_current = (idx == self.current_image_index)
            file_button = CTkButton(
                self.file_list_scroll,
                text=img_path.name,
                anchor="w",
                fg_color=("gray75", "gray25") if is_current else "transparent",
                hover_color=("gray86", "gray17"),
                command=lambda p=img_path: self.display_info(str(p), is_selected=True)
            )
            file_button.pack(fill="x", pady=1)

        # Show/hide scrollbar based on content size
        self.file_list_scroll.update_idletasks()
        if self.file_list_scroll._parent_canvas.yview() != (0.0, 1.0):
            # Content is larger than visible area, show scrollbar
            self.file_list_scroll._scrollbar.grid()
        else:
            # Content fits in visible area, hide scrollbar
            self.file_list_scroll._scrollbar.grid_remove()

        # Show file list if there are multiple images
        if len(self.current_dir_images) > 1 and not self.file_list_visible:
            self.toggle_file_list()

    def display_info(self, event, is_selected=False):
        self.status_bar.unbind()
        # stop update thread when reading first image
        self.update_checker.close_thread()
        # selected or drag and drop
        if is_selected:
            if event == "":
                return
            new_path = Path(event)
        else:
            new_path = Path(event.data.replace("}", "").replace("{", ""))

        # detect suffix and read
        if new_path.suffix.lower() in SUPPORTED_FORMATS:
            self.file_path = new_path
            with open(self.file_path, "rb") as f:
                self.image_data = ImageDataReader(f)
                if (
                    not self.image_data.tool
                    or self.image_data.status.name == "FORMAT_ERROR"
                ):
                    self.unsupported_format(MESSAGE["format_error"])
                elif self.image_data.status.name == "COMFYUI_ERROR":
                    self.unsupported_format(
                        MESSAGE["comfyui_error"], url=URL["comfyui"], raw=True
                    )
                else:
                    self.readable = True
                    # insert prompt
                    if not self.image_data.is_sdxl:
                        self.positive_box.display(self.image_data.positive)
                        self.negative_box.display(self.image_data.negative)
                    else:
                        self.positive_box.display(self.image_data.positive_sdxl)
                        self.negative_box.display(self.image_data.negative_sdxl)
                    self.setting_box.text = self.image_data.setting
                    self.setting_box_parameter.update_text(self.image_data.parameter)
                    self.positive_box.mode_update()
                    self.negative_box.mode_update()
                    if self.button_edit.mode == EditMode.OFF:
                        for button in self.function_buttons:
                            button.enable()
                        self.positive_box.all_on()
                        self.negative_box.all_on()
                    for button in self.edit_buttons:
                        button.enable()
                    self.positive_box.copy_on()
                    self.negative_box.copy_on()
                    if self.image_data.tool != "A1111 webUI":
                        self.button_raw_option_arrow.disable()
                    if self.image_data.is_sdxl:
                        self.button_edit.disable()
                    self.status_bar.success(self.image_data.tool)
                self.image = Image.open(f)
                self.image_tk = CTkImage(self.image)
                self.resize_image()
            if self.button_edit.mode == EditMode.ON:
                self.edit_mode_update()
            # Update file list after loading image
            self.update_file_list()

        # txt importing
        elif new_path.suffix == ".txt":
            if self.button_edit.mode == EditMode.ON:
                with open(new_path, "r") as f:
                    txt_data = ImageDataReader(f, is_txt=True)
                    if txt_data.raw:
                        self.positive_box.text = txt_data.positive
                        self.negative_box.text = txt_data.negative
                        self.setting_box.text = txt_data.setting
                        self.edit_mode_update()
                        self.status_bar.warning(MESSAGE["txt_imported"][0])
                    else:
                        self.status_bar.warning(MESSAGE["txt_error"][-1])
            else:
                self.status_bar.warning(MESSAGE["txt_error"][0])

        else:
            self.unsupported_format(MESSAGE["suffix_error"], True)
            if self.button_edit.mode == EditMode.ON:
                for box in self.boxes:
                    box.edit_off()
            self.button_edit.disable()

    def unsupported_format(self, message, reset_image=False, url="", raw=False):
        self.readable = False
        self.setting_box.text = ""
        self.positive_box.display("")
        self.negative_box.display("")
        self.setting_box_parameter.reset_text()
        for button in self.function_buttons:
            button.disable()
        self.positive_box.all_off()
        self.negative_box.all_off()
        if reset_image:
            self.image_label.configure(image=self.drop_image, text=MESSAGE["drop"][0])
            self.image = None
        else:
            self.button_edit.enable()
        self.status_bar.warning(message[-1])
        if url:
            self.status_bar.link(url)
        if raw:
            self.button_raw.enable()
            self.button_export.enable()

    def resize_image(self, event=None):
        # resize image to window size
        if self.image:
            aspect_ratio = self.image.size[0] / self.image.size[1]
            # fix windows huge image problem under hidpi
            self.scaling = ScalingTracker.get_window_dpi_scaling(self)
            # resize image to window size
            image_frame_height = (
                self.image_frame.winfo_height()
                if self.image_frame.winfo_height() > 2
                else 560
            )
            image_frame_width = (
                self.image_frame.winfo_width() - 5
                if self.image_frame.winfo_width() > 2
                else 560
            )
            if self.image.size[0] > self.image.size[1]:
                self.image_tk.configure(
                    size=tuple(
                        int(num / self.scaling)
                        for num in (image_frame_width, image_frame_width / aspect_ratio)
                    )
                )
            else:
                self.image_tk.configure(
                    size=tuple(
                        int(num / self.scaling)
                        for num in (
                            image_frame_height * aspect_ratio,
                            image_frame_height,
                        )
                    )
                )
            # display image
            self.image_label.configure(image=self.image_tk, text="")

    def copy_to_clipboard(self, content):
        try:
            pyperclip.copy(content)
        except:
            print("Copy error")
        else:
            self.status_bar.clipboard()

    # alt option menu button trigger for CTkOptionMenu
    @staticmethod
    def option_open(button: CTkButton, option_menu: CTkOptionMenu):
        option_menu._dropdown_menu.open(
            button.winfo_rootx(),
            button.winfo_rooty()
            + button._apply_widget_scaling(button._current_height + 0),
        )

    def export_txt(self, export_mode: str = None):
        if not export_mode:
            with open(self.file_path.with_suffix(".txt"), "w", encoding="utf-8") as f:
                f.write(self.image_data.raw)
                self.status_bar.success(MESSAGE["alongside"][0])
        else:
            match export_mode:
                case "select directory":
                    path = filedialog.asksaveasfilename(
                        title="Select directory",
                        initialdir=self.file_path.parent,
                        initialfile=self.file_path.stem,
                        filetypes=(("text file", "*.txt"),),
                    )
                    if path:
                        with open(
                            Path(path).with_suffix(".txt"), "w", encoding="utf-8"
                        ) as f:
                            f.write(self.image_data.raw)
                            self.status_bar.success(MESSAGE["txt_select"][0])

    def remove_data(self, remove_mode: str = None):
        image_without_exif = self.image_data.remove_data(self.file_path)
        new_stem = self.file_path.stem + "_data_removed"
        new_path = self.file_path.with_stem(new_stem)
        if not remove_mode:
            try:
                self.image_data.save_image(
                    self.file_path, new_path, self.image_data.format
                )
            except:
                print("Remove error")
            else:
                self.status_bar.success(MESSAGE["suffix"][0])
        else:
            match remove_mode:
                case "overwrite the original image":
                    try:
                        self.image_data.save_image(
                            self.file_path, self.file_path, self.image_data.format
                        )
                    except:
                        print("Remove error")
                    else:
                        self.status_bar.success(MESSAGE["overwrite"][0])
                case "select directory":
                    path = filedialog.asksaveasfilename(
                        title="Select directory",
                        initialdir=self.file_path.parent,
                        initialfile=new_path.name,
                    )
                    if path:
                        try:
                            self.image_data.save_image(
                                self.file_path, path, self.image_data.format
                            )
                        except:
                            print("Remove error")
                        else:
                            self.status_bar.success(MESSAGE["remove_select"][0])

    def save_data(self, save_mode: str = None):
        with Image.open(self.file_path) as image:
            new_stem = self.file_path.stem + "_edited"
            new_path = self.file_path.with_stem(new_stem)
            data = (
                self.positive_box.text
                + "Negative prompt: "
                + self.negative_box.text
                + self.setting_box.ctext
            )
            if not save_mode:
                try:
                    self.image_data.save_image(
                        self.file_path, new_path, self.image_data.format, data
                    )
                except:
                    print("Save error")
                else:
                    self.status_bar.success(MESSAGE["suffix"][0])
            else:
                match save_mode:
                    case "overwrite the original image":
                        try:
                            self.image_data.save_image(
                                self.file_path,
                                self.file_path,
                                self.image_data.format,
                                data,
                            )
                        except:
                            print("Save error")
                        else:
                            self.status_bar.success(MESSAGE["overwrite"][0])
                    case "select directory":
                        path = filedialog.asksaveasfilename(
                            title="Select directory",
                            initialdir=self.file_path.parent,
                            initialfile=new_path.name,
                        )
                        if path:
                            try:
                                self.image_data.save_image(
                                    self.file_path, path, self.image_data.format, data
                                )
                            except:
                                print("Save error")
                            else:
                                self.status_bar.success(MESSAGE["remove_select"][0])

    def copy_raw(self, copy_mode: str = None):
        match copy_mode:
            case "single line prompt":
                self.copy_to_clipboard(self.image_data.prompt_to_line())

    def edit_mode_switch(self):
        match self.button_edit.mode:
            case EditMode.OFF:
                self.button_edit.mode = EditMode.ON
                self.button_edit.image = self.edit_off_image
                self.button_edit.switch_on()
                self.positive_box.edit_on()
                self.negative_box.edit_on()
                self.setting_box.edit_on()
                if self.button_view_setting.mode == SettingMode.SIMPLE:
                    self.setting_mode_switch()
                for button in self.non_edit_buttons:
                    button.disable()
                self.button_save.enable()
                self.status_bar.info(MESSAGE["edit"][0])
            case EditMode.ON:
                self.button_edit.mode = EditMode.OFF
                self.button_edit.image = self.edit_image
                self.button_edit.switch_off()
                self.positive_box.edit_off()
                self.negative_box.edit_off()
                self.setting_box.edit_off()
                if self.readable:
                    for button in self.non_edit_buttons:
                        button.enable()
                self.button_save.disable()
                self.status_bar.info(MESSAGE["edit"][-1])

    def edit_mode_update(self):
        match self.button_edit.mode:
            case EditMode.OFF:
                self.positive_box.edit_off()
                self.negative_box.edit_off()
                self.setting_box.edit_off()
                if self.readable:
                    for button in self.non_edit_buttons:
                        button.enable()
                self.button_save.disable()
            case EditMode.ON:
                self.positive_box.edit_on()
                self.negative_box.edit_on()
                self.setting_box.edit_on()
                for button in self.non_edit_buttons:
                    button.disable()
                self.button_save.enable()

    def setting_mode_switch(self):
        match self.button_view_setting.mode:
            case SettingMode.NORMAL:
                self.button_view_setting.mode = SettingMode.SIMPLE
                self.setting_mode = SettingMode.SIMPLE
                if self.setting_visible:
                    self.setting_box.pack_forget()
                    self.setting_box_simple.pack(fill="both", expand=True)
                self.status_bar.info(MESSAGE["view_setting"][0])
            case SettingMode.SIMPLE:
                self.button_view_setting.mode = SettingMode.NORMAL
                self.setting_mode = SettingMode.NORMAL
                if self.setting_visible:
                    self.setting_box_simple.pack_forget()
                    self.setting_box.pack(fill="both", expand=True)
                self.status_bar.info(MESSAGE["view_setting"][-1])

    def _toggle_section(self, frame, row_index, is_visible_attr, button, parent_frame=None, expanded_pady=(0, 20)):
        """Generic toggle for collapsible sections"""
        is_visible = getattr(self, is_visible_attr)
        if is_visible:
            # Hide content
            frame.pack_forget()
            self.rowconfigure(row_index, weight=0, minsize=0)
            setattr(self, is_visible_attr, False)
            button.configure(image=self.arrow_right_image)
            # Reduce parent frame padding when collapsed
            if parent_frame:
                parent_frame.grid(
                    row=row_index, column=1, columnspan=6, sticky="news",
                    padx=(0, 20), pady=(0, 5)
                )
        else:
            # Show content
            frame.pack(fill="both", expand=True)
            self.rowconfigure(row_index, weight=1)
            setattr(self, is_visible_attr, True)
            button.configure(image=self.arrow_down_image)
            # Restore parent frame padding when expanded
            if parent_frame:
                parent_frame.grid(
                    row=row_index, column=1, columnspan=6, sticky="news",
                    padx=(0, 20), pady=expanded_pady
                )

    def toggle_negative_prompt(self):
        self._toggle_section(
            self.negative_box.prompt_frame,
            1,
            'negative_prompt_visible',
            self.negative_box.button_toggle_icon,
            self.negative_box.viewer_frame,
            expanded_pady=(0, 0)  # Negative Prompt has no bottom padding
        )

    def toggle_setting(self):
        self._toggle_section(
            self.setting_content_frame,
            2,
            'setting_visible',
            self.button_toggle_setting_icon,
            self.setting_frame,
            expanded_pady=(0, 20)  # Setting has bottom padding
        )

    def select_image(self):
        initialdir = self.file_path.parent if self.file_path else "/"
        return filedialog.askopenfilename(
            title="Select your image file",
            initialdir=initialdir,
            filetypes=(("image files", "*.png *.jpg *jpeg *.webp"),),
        )


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()

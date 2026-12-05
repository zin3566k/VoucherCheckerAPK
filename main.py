import threading
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from checker_core import check_codes_batch


class VoucherCheckerLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=16, spacing=12, **kwargs)

        self.title_label = Label(
            text="VOUCHER CODE CHECKER",
            size_hint_y=None,
            height=48,
            bold=True,
            font_size="20sp",
        )
        self.add_widget(self.title_label)

        self.code_input = TextInput(
            hint_text="Voucher Code ထည့်ပါ (space/comma ခြား၍ အများထည့်နိုင်သည်)",
            multiline=True,
            size_hint_y=None,
            height=110,
            font_size="16sp",
        )
        self.add_widget(self.code_input)

        self.check_btn = Button(
            text="Check Voucher",
            size_hint_y=None,
            height=52,
            font_size="17sp",
        )
        self.check_btn.bind(on_press=self.on_check_press)
        self.add_widget(self.check_btn)

        self.status_label = Label(
            text="အသင့်ရှိပါသည်။",
            size_hint_y=None,
            height=32,
            font_size="14sp",
        )
        self.add_widget(self.status_label)

        self.result_output = TextInput(
            text="",
            readonly=True,
            font_size="14sp",
        )
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.result_output)
        self.add_widget(scroll)

    def on_check_press(self, _instance):
        raw = self.code_input.text.strip()
        if not raw:
            self.status_label.text = "Voucher Code ထည့်ရန် လိုအပ်ပါသည်။"
            return

        self.check_btn.disabled = True
        self.status_label.text = "Portal / Session ရှာဖွေပြီး စစ်ဆေးနေသည်..."
        self.result_output.text = ""

        threading.Thread(target=self._worker, args=(raw,), daemon=True).start()

    def _worker(self, raw):
        lines = check_codes_batch(raw)
        Clock.schedule_once(lambda _dt: self._finish(lines), 0)

    def _finish(self, lines):
        self.result_output.text = "\n".join(lines)
        self.status_label.text = "ပြီးပါပြီ။"
        self.check_btn.disabled = False


class VoucherCheckerApp(App):
    def build(self):
        self.title = "Voucher Checker"
        return VoucherCheckerLayout()


if __name__ == "__main__":
    VoucherCheckerApp().run()

from django import forms
from django.conf import settings

from .languages import LANGUAGES
from django.utils.translation import gettext_lazy as _


class DictionaryUploadForm(forms.Form):
    file = forms.FileField(
        label=_("Файл словаря"),
        help_text=_("StarDict (архив .zip/.tar.* с .ifo/.idx/.dict) или TSV: слово<TAB>перевод1; перевод2"),
    )
    name = forms.CharField(label=_("Название"), required=False, max_length=200)
    source_lang = forms.ChoiceField(label=_("С языка"), choices=LANGUAGES, initial="en")
    target_lang = forms.ChoiceField(label=_("На язык"), choices=LANGUAGES, initial="ru")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if f.size > settings.MAX_DICTIONARY_UPLOAD_BYTES:
            raise forms.ValidationError(_("Файл слишком большой"))
        return f

/* Turns a dictated sentence in Arabic script into Tunisian darija in Latin letters (Arabizi),
   so that what the user says by voice is written like what they type: "قديش عندي" -> "9addech 3andi".
   Common words come from a small dictionary; anything else is transliterated letter by letter. */
(function () {
  const WORDS = {
    'قديش': '9addech', 'قداش': '9addech', 'قدّاش': '9addech', 'عندي': '3andi', 'عندك': '3andek', 'عندو': '3andou',
    'في': 'fi', 'فى': 'fi', 'فل': 'fel', 'متاعي': 'mte3i', 'متاعك': 'mte3ek', 'متاعو': 'mte3ou', 'نتاعي': 'mte3i',
    'نحب': 'nheb', 'نحبّ': 'nheb', 'تحب': 't7eb', 'نخلص': 'nkhalles', 'خلصلي': 'khallasli', 'خلّصلي': 'khallasli',
    'خلص': 'khalles', 'فاتورة': 'factoura', 'فاتورات': 'factourat', 'فاكتورة': 'factoura', 'فكتورة': 'factoura',
    'الضو': 'dhaw', 'ضو': 'dhaw', 'الماء': 'el me', 'الما': 'el me', 'الستاغ': 'STEG', 'الصوناد': 'SONEDE',
    'الكونت': 'el compte', 'كونت': 'compte', 'الحساب': 'el 7seb', 'حساب': '7seb', 'الوالت': 'el wallet', 'والت': 'wallet', 'الولت': 'el wallet', 'الولد': 'el wallet', 'الواليت': 'el wallet',
    'فلوس': 'flous', 'فلوسي': 'flousi', 'الفلوس': 'el flous', 'دينار': 'DT', 'دنانير': 'DT', 'مية': 'mya', 'ألف': 'alf', 'الف': 'alf',
    'برشا': 'barcha', 'شوية': 'chwaya', 'شوي': 'chwaya', 'شنوة': 'chnowa', 'شنوا': 'chnowa', 'شنو': 'chnou', 'كيفاش': 'kifech',
    'وقتاش': 'wa9tech', 'علاش': '3lech', 'وين': 'win', 'باش': 'bech', 'بش': 'bech', 'نجم': 'nnajem', 'تنجم': 'tnajjem',
    'نسحب': 'nos7ob', 'سحب': 's7ob', 'نبعث': 'nab3ath', 'ابعث': 'ab3ath', 'نوصل': 'nousel', 'نعمل': 'na3mel', 'نشري': 'nechri',
    'اليوم': 'elyoum', 'الشهر': 'chhar', 'شهر': 'chhar', 'هالشهر': 'hal chhar', 'هالجمعة': 'hal jem3a', 'الجمعة': 'el jem3a', 'غدوة': 'ghodwa', 'البارح': 'elbere7',
    'هذا': 'hedha', 'هاذا': 'hedha', 'هذي': 'hedhi', 'هاذي': 'hedhi', 'أنا': 'ana', 'انا': 'ana', 'إنتي': 'enti', 'انتي': 'enti',
    'إنت': 'enti', 'انت': 'enti', 'عسلامة': '3aslema', 'سلام': 'salam', 'يعيشك': 'y3aychek', 'برك': 'bark', 'مرسي': 'merci',
    'لا': 'le', 'إيه': 'ey', 'ايه': 'ey', 'باهي': 'behi', 'كريدي': 'crédit', 'قرض': '9ardh', 'سلفة': 'selfa', 'تسبقة': 'tasbi9a',
    'تأمين': 'assurance', 'التأمين': 'el assurance', 'اسورانس': 'assurance', 'أسورانس': 'assurance',
    'ريشارج': 'recharge', 'شحن': 'recharge', 'تيليفون': 'telifoun', 'تليفون': 'telifoun', 'التليفون': 'el telifoun',
    'ربحت': 'rba7t', 'صرفت': 'sraft', 'مدخول': 'madkhoul', 'نوفر': 'nwaffer', 'توفير': 'twaffir', 'هدف': 'hadaf',
    'عمرة': '3omra', 'حج': '7ajj', 'منين': 'mnin', 'كان': 'ken', 'مع': 'm3a', 'على': '3la', 'من': 'men', 'و': 'w',
    'ولا': 'walla', 'والا': 'walla', 'ما': 'ma', 'موش': 'mouch', 'مش': 'mouch', 'حاجة': '7aja', 'بيع': 'bi3', 'بعت': 'bi3t',
    'نبيع': 'nbi3', 'كيلو': 'kg', 'بلاستيك': 'plastique', 'كرطون': 'karton', 'نقاطي': 'no9ati', 'نقاط': 'no9at', 'سكور': 'score'
  };
  const L = {'ا': 'a', 'أ': 'a', 'إ': 'i', 'آ': 'a', 'ب': 'b', 'ت': 't', 'ث': 'th', 'ج': 'j', 'ح': '7', 'خ': 'kh', 'د': 'd',
    'ذ': 'dh', 'ر': 'r', 'ز': 'z', 'س': 's', 'ش': 'ch', 'ص': 's', 'ض': 'dh', 'ط': 't', 'ظ': 'dh', 'ع': '3', 'غ': 'gh', 'ف': 'f',
    'ق': '9', 'ك': 'k', 'ل': 'l', 'م': 'm', 'ن': 'n', 'ه': 'h', 'ة': 'a', 'ى': 'a', 'ء': '2', 'ئ': '2', 'ؤ': '2', 'ڨ': 'g', 'پ': 'p', 'ڤ': 'v'};
  const AR = /[؀-ۿ]/;

  function word(w) {
    if (WORDS[w]) return WORDS[w];
    let pre = '';
    if (w.length > 3 && w.startsWith('ال')) { pre = 'el '; w = w.slice(2); if (WORDS[w]) return pre + WORDS[w]; }
    let out = '';
    for (let i = 0; i < w.length; i++) {
      const c = w[i];
      if (c === 'و') out += i === 0 ? 'w' : 'ou';
      else if (c === 'ي') out += i === 0 ? 'y' : 'i';
      else out += L[c] !== undefined ? L[c] : c;
    }
    return pre + out;
  }

  window.toArabizi = function (text) {
    if (!text || !AR.test(text)) return text;
    let t = text.normalize('NFKC')
      .replace(/[ً-ْـ]/g, '')               // harakat, tatweel
      .replace(/[٠-٩]/g, d => d.charCodeAt(0) - 0x0660)   // Arabic-Indic digits
      .replace(/؟/g, '?').replace(/،/g, ',').replace(/؛/g, ';');
    return t.split(/(\s+|[?,;.!])/).map(p => AR.test(p) ? word(p) : p).join('').replace(/\s+/g, ' ').trim()
      .replace(/\bfi el /g, 'fel ')                                   // "في ال..." -> "fel ..."
      .replace(/\bfactoura (dhaw|el me|STEG|SONEDE)\b/g, 'factourat $1');
  };
})();

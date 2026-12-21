package com.screenshotrenamer.nano

import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

object FieldExtractor {
    private val MONTHS = mapOf(
        "jan" to 1, "january" to 1,
        "feb" to 2, "february" to 2,
        "mar" to 3, "march" to 3,
        "apr" to 4, "april" to 4,
        "may" to 5,
        "jun" to 6, "june" to 6,
        "jul" to 7, "july" to 7,
        "aug" to 8, "august" to 8,
        "sep" to 9, "sept" to 9, "september" to 9,
        "oct" to 10, "october" to 10,
        "nov" to 11, "november" to 11,
        "dec" to 12, "december" to 12,
    )

    private val MONTH_PAT = MONTHS.keys.sortedByDescending { it.length }.joinToString("|")

    private val UTILITY_PROVIDERS = listOf(
        Regex("\\bjio\\w*\\b|jiountber|jiofibar") to "jio",
        Regex("\\bairtel\\b") to "airtel",
        Regex("\\bvodafon\\w*|vodatone|vodatbre") to "vodafone",
        Regex("myli\\.in|\\bvi\\s+bill\\b") to "vi",
        Regex("\\bbsnl\\b") to "bsnl",
        Regex("\\btneb\\b") to "tneb",
        Regex("\\bbescom\\b") to "bescom",
        Regex("\\btata\\s*power\\b") to "tata-power",
        Regex("\\badani\\b") to "adani",
        Regex("\\bact\\s*fibernet\\b|\\bact\\b.*broadband") to "act",
        Regex("\\bhathway\\b") to "hathway",
        Regex("\\bflorida\\s*pow[eo]r\\b|\\bfpl\\b") to "fpl",
        Regex("\\bmaine\\s*natural\\s*gas\\b") to "maine-gas",
        Regex("\\bmahanagar\\s*gas\\b") to "mgl",
        Regex("\\bindane\\b") to "indane",
        Regex("\\bverizon\\b") to "verizon",
    )

    private val CHAT_APPS = listOf(
        Regex("\\bsnapchat\\b|new\\s*snap|now\\s*snap|newshap|send\\s*a\\s*chat") to "snapchat",
        Regex("\\bwhatsapp\\b|type\\s*a\\s*message|end-to-end\\s*encrypted") to "whatsapp",
        Regex("\\btelegram\\b|forwarded\\s*from") to "telegram",
        Regex("\\binstagram\\b") to "instagram",
        Regex("\\bfacebook\\b|\\bmessenger\\b|friend\\s*requests?") to "facebook",
        Regex("\\bdiscord\\b") to "discord",
        Regex("\\bslack\\b") to "slack",
    )

    private fun formatYmd(year: Int, month: Int, day: Int): String? {
        if (month !in 1..12 || day !in 1..31) return null
        val cal = Calendar.getInstance().apply {
            isLenient = false
            set(year, month - 1, day)
        }
        return try {
            cal.time
            String.format(Locale.US, "%04d-%02d-%02d", year, month, day)
        } catch (_: Exception) {
            null
        }
    }

    private fun normalizeOcrYear(rawYear: String): Int? {
        val cleaned = rawYear.lowercase().replace('c', '0').replace('o', '0')
        val yr = cleaned.toIntOrNull() ?: return null
        val full = if (cleaned.length == 2) yr + 2000 else yr
        return if (full in 1990..2099) full else null
    }

    fun extractDate(text: String, fallbackModifiedMs: Long? = null): String? {
        if (text.isNotBlank()) {
            Regex("\\b(20\\d{2}|19\\d{2})[-/](\\d{1,2})[-/](\\d{1,2})\\b").find(text)?.let { m ->
                formatYmd(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt())?.let { return it }
            }

            Regex("\\b(\\d{1,2})[-/](\\d{1,2})[-/](20\\d{2}|19\\d{2})\\b").find(text)?.let { m ->
                val d = m.groupValues[1].toInt()
                val mo = m.groupValues[2].toInt()
                val y = m.groupValues[3].toInt()
                if (mo <= 12) formatYmd(y, mo, d)?.let { return it }
                else if (d <= 12) formatYmd(y, d, mo)?.let { return it }
            }

            Regex(
                "(1\\d|2\\d|3[01]|0?[1-9])\\s*[-/,]?\\s*($MONTH_PAT)\\s*[-/,]?\\s*(\\d[0-9co]{3})(?![:\\d])",
                RegexOption.IGNORE_CASE,
            ).find(text)?.let { m ->
                val day = m.groupValues[1].toInt()
                val month = MONTHS[m.groupValues[2].lowercase()] ?: return@let
                val year = normalizeOcrYear(m.groupValues[3]) ?: return@let
                formatYmd(year, month, day)?.let { return it }
            }

            Regex(
                "\\b($MONTH_PAT)\\s*[-/,]?\\s*(\\d{1,2})\\s*[,/-]?\\s*(\\d[0-9co]{3})\\b",
                RegexOption.IGNORE_CASE,
            ).find(text)?.let { m ->
                val month = MONTHS[m.groupValues[1].lowercase()] ?: return@let
                val day = m.groupValues[2].toInt()
                val year = normalizeOcrYear(m.groupValues[3]) ?: return@let
                formatYmd(year, month, day)?.let { return it }
            }

            Regex(
                "(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|Sar)[,\\s]*(\\d{1,2})\\s*($MONTH_PAT)",
                RegexOption.IGNORE_CASE,
            ).find(text)?.let { m ->
                val day = m.groupValues[1].toInt()
                val month = MONTHS[m.groupValues[2].lowercase()] ?: return@let
                val cal = Calendar.getInstance()
                if (fallbackModifiedMs != null && fallbackModifiedMs > 0) {
                    cal.timeInMillis = fallbackModifiedMs
                }
                formatYmd(cal.get(Calendar.YEAR), month, day)?.let { return it }
            }

            Regex("\\b($MONTH_PAT)\\s*[-/,]?\\s*(20\\d{2})\\b", RegexOption.IGNORE_CASE).find(text)?.let { m ->
                val month = MONTHS[m.groupValues[1].lowercase()] ?: return@let
                val year = m.groupValues[2].toInt()
                return String.format(Locale.US, "%04d-%02d", year, month)
            }
        }

        if (fallbackModifiedMs != null && fallbackModifiedMs > 0) {
            return SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date(fallbackModifiedMs))
        }
        return null
    }

    private fun cleanStation(raw: String): String {
        var s = Regex("\\([^)]*\\)").replace(raw, "").trim()
        s = Regex("\\b(?:IRCTC|BOARDING|BOOKED|FROM|TO|AT|JN|CITY|CANT|CANTT|BO|TERMINUS|T|NE|CENTRAL)\\b\\.?", RegexOption.IGNORE_CASE).replace(s, "")
        s = Regex("(?:CITY|CANTT|CANT|BO)$", RegexOption.IGNORE_CASE).replace(s, "")
        s = Regex("[^A-Za-z ]").replace(s, " ")
        s = Regex("\\s+").replace(s, " ").trim()
        return s.split(" ").firstOrNull { it.isNotEmpty() } ?: ""
    }

    fun extractFields(label: String, text: String, fallbackModifiedMs: Long? = null): Map<String, String> {
        val fields = linkedMapOf<String, String>()
        extractDate(text, fallbackModifiedMs)?.let { fields["date"] = it }
        val low = text.lowercase()

        when (label) {
            "movie" -> {
                val cleaned = Regex("^(?:Order\\s*Details|M-?Ticket)\\s*", RegexOption.IGNORE_CASE).replace(text, "").trim()
                val pat = Regex(
                    "^(.{2,60}?)(?=\\s*(?:\\((?:Hindi|English|Tamil|Telugu|Malayalam|Kannada|U/A|UA|U|A|DOLBY)[^)]*\\)|" +
                        "[-|]\\s*(?:Hindi|English|Tamil|Telugu)|" +
                        "\\b(?:U/A|UIAI|UA|2D|3D|IMAX|M-?Ticke[tr]|Hindi|English)\\b|U/A|12D|\\d+HR))",
                    RegexOption.IGNORE_CASE,
                )
                pat.find(cleaned)?.let { m ->
                    var title = m.groupValues[1].trim(' ', ':', '-', '|')
                    if (':' in title && title.length > 22) {
                        title = title.substringBefore(':').trim()
                    }
                    title = Regex("([a-z])([A-Z])").replace(title, "$1 $2")
                    if (title.length >= 2 && !title.lowercase().startsWith("crder")) {
                        fields["movie_name"] = title
                    }
                }
            }
            "ticket" -> {
                when {
                    listOf("irctc", "pnr", "sleeper", "train", "boardingfrom", "boarding from", "express", "exp").any { it in low } ->
                        fields["mode"] = "train"
                    listOf("flight", "boarding pass", "indigo", "air india", "vistara", "spicejet", "akasa", "airlines").any { it in low } ->
                        fields["mode"] = "flight"
                    listOf("redbus", "abhibus", "ksrtc", "msrtc", "volvo", "bus").any { it in low } ->
                        fields["mode"] = "bus"
                }
                Regex("([A-Z]{3,}[A-Z\\s.]{0,18}?)\\s*\\([A-Z0-9]{2,5}\\)\\s+([A-Z]{3,}[A-Z\\s.]{0,18}?)\\s*\\([A-Z0-9]{2,5}\\)")
                    .find(text)?.let { m ->
                        val src = cleanStation(m.groupValues[1])
                        val dst = cleanStation(m.groupValues[2])
                        if (src.isNotEmpty() && dst.isNotEmpty() && src != dst) {
                            fields["route"] = "$src-$dst"
                        }
                    }
                if ("route" !in fields) {
                    for (op in listOf("irctc", "indigo", "air india", "vistara", "spicejet", "redbus", "abhibus", "paytm")) {
                        if (op in low) {
                            fields["operator"] = op
                            break
                        }
                    }
                }
            }
            "utility" -> {
                for ((pat, name) in UTILITY_PROVIDERS) {
                    if (pat.containsMatchIn(low)) {
                        fields["provider"] = name
                        break
                    }
                }
            }
            "chatapp" -> {
                for ((pat, app) in CHAT_APPS) {
                    if (pat.containsMatchIn(low)) {
                        fields["app"] = app
                        break
                    }
                }
            }
        }
        return fields
    }
}


package com.screenshotrenamer.nano

object FileNamer {
    private val CATEGORY_PREFIX = mapOf(
        "movie" to "movie",
        "ticket" to "ticket",
        "utility" to "utility",
        "chatapp" to "chat",
    )

    private val FORBIDDEN = Regex("[/\\\\:*?\"<>|]")

    fun sanitizeSlug(value: String, maxLen: Int = 36): String {
        var s = value.lowercase().trim()
        s = FORBIDDEN.replace(s, "")
        s = Regex("[\\s_]+").replace(s, "-")
        s = Regex("[^a-z0-9-]").replace(s, "")
        s = Regex("-{2,}").replace(s, "-").trim('-')
        return s.take(maxLen).trim('-')
    }

    fun buildName(
        label: String,
        fields: Map<String, String>,
        ext: String,
        existingNames: Set<String> = emptySet(),
        maxStemLen: Int = 80,
    ): String {
        val prefix = CATEGORY_PREFIX[label] ?: sanitizeSlug(label).ifEmpty { "file" }
        val orderedKeys = when (label) {
            "movie" -> listOf("movie_name", "date")
            "ticket" -> listOf("mode", "route", "operator", "date")
            "utility" -> listOf("provider", "date")
            "chatapp" -> listOf("app", "date")
            else -> listOf("date")
        }

        val parts = mutableListOf(prefix)
        for (key in orderedKeys) {
            val raw = fields[key] ?: continue
            val slug = sanitizeSlug(raw)
            if (slug.isNotEmpty() && slug !in parts) {
                parts.add(slug)
            }
        }

        var stem = parts.joinToString("_")
        if (stem.length > maxStemLen) {
            stem = stem.take(maxStemLen).trimEnd('_', '-')
        }

        val normExt = when {
            ext.isEmpty() -> ""
            ext.startsWith(".") -> ext.lowercase()
            else -> ".${ext.lowercase()}"
        }

        var candidate = "$stem$normExt"
        var counter = 2
        while (candidate in existingNames) {
            candidate = "${stem}_$counter$normExt"
            counter++
        }
        return candidate
    }
}


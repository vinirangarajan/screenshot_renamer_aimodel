package com.screenshotrenamer.nano

import android.content.Context
import org.json.JSONObject
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.sqrt

data class ClassificationResult(
    val label: String,
    val confidence: Float,
    val autoRename: Boolean,
)

class NanoClassifier(context: Context, assetName: String = "nano_model.json") {
    private val classes: List<String>
    private val threshold: Double
    private val minChars: Int
    private val ngramMin: Int
    private val ngramMax: Int
    private val vocab: Map<String, Int>
    private val idf: DoubleArray
    private val coef: Array<DoubleArray>
    private val intercept: DoubleArray

    init {
        val raw = context.assets.open(assetName).bufferedReader().use { it.readText() }
        val json = JSONObject(raw)

        val classesArr = json.getJSONArray("classes")
        classes = List(classesArr.length()) { classesArr.getString(it) }
        threshold = json.getDouble("threshold")
        minChars = json.getInt("min_chars")
        ngramMin = json.getInt("ngram_min")
        ngramMax = json.getInt("ngram_max")

        val vocabObj = json.getJSONObject("vocab")
        val vocabMap = HashMap<String, Int>(vocabObj.length())
        val keys = vocabObj.keys()
        while (keys.hasNext()) {
            val k = keys.next()
            vocabMap[k] = vocabObj.getInt(k)
        }
        vocab = vocabMap

        val idfArr = json.getJSONArray("idf")
        idf = DoubleArray(idfArr.length()) { idfArr.getDouble(it) }

        val coefArr = json.getJSONArray("coef")
        coef = Array(coefArr.length()) { c ->
            val row = coefArr.getJSONArray(c)
            DoubleArray(row.length()) { i -> row.getDouble(i) }
        }

        val intArr = json.getJSONArray("intercept")
        intercept = DoubleArray(intArr.length()) { intArr.getDouble(it) }
    }

    fun cleanText(text: String): String {
        var t = text.lowercase()
        t = Regex("\\b2d\\b").replace(t, " twod ")
        t = Regex("\\b3d\\b").replace(t, " threed ")
        t = Regex("\\d+").replace(t, " ")
        t = Regex("[^a-z\\s]").replace(t, " ")
        return Regex("\\s+").replace(t, " ").trim()
    }

    fun predict(rawText: String): ClassificationResult {
        val cleaned = cleanText(rawText)
        val counts = HashMap<Int, Int>()

        if (cleaned.isNotEmpty()) {
            for (word in cleaned.split(" ")) {
                if (word.isEmpty()) continue
                val padded = " $word "
                val len = padded.length
                for (n in ngramMin..ngramMax) {
                    if (len < n) continue
                    for (i in 0..(len - n)) {
                        val idx = vocab[padded.substring(i, i + n)] ?: continue
                        counts[idx] = (counts[idx] ?: 0) + 1
                    }
                }
            }
        }

        val weights = HashMap<Int, Double>(counts.size)
        var normSq = 0.0
        for ((idx, tf) in counts) {
            val w = (1.0 + ln(tf.toDouble())) * idf[idx]
            weights[idx] = w
            normSq += w * w
        }
        if (normSq > 0.0) {
            val invNorm = 1.0 / sqrt(normSq)
            for (idx in weights.keys) {
                weights[idx] = weights.getValue(idx) * invNorm
            }
        }

        val logits = DoubleArray(classes.size)
        var maxLogit = Double.NEGATIVE_INFINITY
        for (c in classes.indices) {
            var sum = intercept[c]
            val row = coef[c]
            for ((idx, value) in weights) {
                sum += row[idx] * value
            }
            logits[c] = sum
            if (sum > maxLogit) maxLogit = sum
        }

        var expSum = 0.0
        val exps = DoubleArray(classes.size)
        for (c in classes.indices) {
            val e = exp(logits[c] - maxLogit)
            exps[c] = e
            expSum += e
        }

        var bestIdx = 0
        var bestProb = 0.0
        for (c in classes.indices) {
            val p = exps[c] / expSum
            if (p > bestProb) {
                bestProb = p
                bestIdx = c
            }
        }

        val autoRename = bestProb >= threshold && cleaned.length >= minChars
        return ClassificationResult(
            label = classes[bestIdx],
            confidence = bestProb.toFloat(),
            autoRename = autoRename,
        )
    }
}


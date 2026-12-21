package com.screenshotrenamer.nano

import android.net.Uri
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.documentfile.provider.DocumentFile
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.Executors

data class PreviewItem(
    val doc: DocumentFile,
    val oldName: String,
    val proposedName: String?,
    val label: String,
    val confidence: Float,
    val autoRename: Boolean,
)

class MainActivity : AppCompatActivity() {
    private lateinit var classifier: NanoClassifier
    private val textRecognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    private val executor = Executors.newSingleThreadExecutor()

    private lateinit var statusText: TextView
    private lateinit var btnPickFolder: Button
    private lateinit var btnRenameAll: Button
    private lateinit var btnUndo: Button
    private lateinit var adapter: PreviewAdapter

    private val currentItems = mutableListOf<PreviewItem>()
    private val lastBatch = mutableListOf<Pair<DocumentFile, String>>() // doc -> oldName

    private val pickFolderLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri: Uri? ->
        if (uri != null) {
            scanFolder(uri)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        classifier = NanoClassifier(this)

        statusText = findViewById(R.id.statusText)
        btnPickFolder = findViewById(R.id.btnPickFolder)
        btnRenameAll = findViewById(R.id.btnRenameAll)
        btnUndo = findViewById(R.id.btnUndo)

        adapter = PreviewAdapter(currentItems)
        findViewById<RecyclerView>(R.id.recyclerView).apply {
            layoutManager = LinearLayoutManager(this@MainActivity)
            adapter = this@MainActivity.adapter
        }

        btnPickFolder.setOnClickListener { pickFolderLauncher.launch(null) }
        btnRenameAll.setOnClickListener { applyRenames() }
        btnUndo.setOnClickListener { undoLastBatch() }
    }

    private fun scanFolder(treeUri: Uri) {
        val root = DocumentFile.fromTreeUri(this, treeUri) ?: return
        val imageExts = setOf("png", "jpg", "jpeg", "webp")
        val files = root.listFiles().filter { doc ->
            val name = doc.name?.lowercase() ?: return@filter false
            doc.isFile && imageExts.any { name.endsWith(".$it") }
        }.sortedBy { it.name }

        if (files.isEmpty()) {
            statusText.text = getString(R.string.no_images_found)
            currentItems.clear()
            adapter.notifyDataSetChanged()
            return
        }

        currentItems.clear()
        adapter.notifyDataSetChanged()
        btnRenameAll.isEnabled = false
        statusText.text = getString(R.string.scanning_count, files.size)

        val existingNames = files.mapNotNull { it.name?.lowercase() }.toMutableSet()
        processNextFile(files, 0, existingNames)
    }

    private fun processNextFile(
        files: List<DocumentFile>,
        index: Int,
        existingNames: MutableSet<String>,
    ) {
        if (index >= files.size) {
            val readyCount = currentItems.count { it.autoRename }
            statusText.text = getString(R.string.scan_complete, currentItems.size, readyCount)
            btnRenameAll.isEnabled = readyCount > 0
            return
        }

        val doc = files[index]
        val oldName = doc.name ?: "unknown"
        val ext = oldName.substringAfterLast('.', "")

        try {
            val image = InputImage.fromFilePath(this, doc.uri)
            textRecognizer.process(image)
                .addOnSuccessListener { visionText ->
                    executor.execute {
                        val ocrText = visionText.text.take(2000)
                        val pred = classifier.predict(ocrText)
                        val proposed = if (pred.autoRename) {
                            val fields = FieldExtractor.extractFields(
                                pred.label,
                                ocrText,
                                fallbackModifiedMs = doc.lastModified(),
                            )
                            val candidate = FileNamer.buildName(pred.label, fields, ext, existingNames)
                            existingNames.add(candidate.lowercase())
                            candidate
                        } else {
                            null
                        }

                        runOnUiThread {
                            currentItems.add(
                                PreviewItem(
                                    doc = doc,
                                    oldName = oldName,
                                    proposedName = proposed,
                                    label = pred.label,
                                    confidence = pred.confidence,
                                    autoRename = pred.autoRename,
                                )
                            )
                            adapter.notifyItemInserted(currentItems.size - 1)
                            processNextFile(files, index + 1, existingNames)
                        }
                    }
                }
                .addOnFailureListener {
                    currentItems.add(PreviewItem(doc, oldName, null, "error", 0f, false))
                    adapter.notifyItemInserted(currentItems.size - 1)
                    processNextFile(files, index + 1, existingNames)
                }
        } catch (_: Exception) {
            currentItems.add(PreviewItem(doc, oldName, null, "error", 0f, false))
            adapter.notifyItemInserted(currentItems.size - 1)
            processNextFile(files, index + 1, existingNames)
        }
    }

    private fun applyRenames() {
        val toRename = currentItems.filter { it.autoRename && it.proposedName != null && it.proposedName != it.oldName }
        if (toRename.isEmpty()) return

        lastBatch.clear()
        var renamed = 0
        for (item in toRename) {
            val target = item.proposedName ?: continue
            if (item.doc.renameTo(target)) {
                lastBatch.add(item.doc to item.oldName)
                renamed++
            }
        }

        btnRenameAll.isEnabled = false
        btnUndo.isEnabled = lastBatch.isNotEmpty()
        statusText.text = getString(R.string.renamed_count, renamed)
        Toast.makeText(this, getString(R.string.renamed_count, renamed), Toast.LENGTH_SHORT).show()
    }

    private fun undoLastBatch() {
        if (lastBatch.isEmpty()) return
        var restored = 0
        for ((doc, oldName) in lastBatch.asReversed()) {
            if (doc.renameTo(oldName)) {
                restored++
            }
        }
        lastBatch.clear()
        btnUndo.isEnabled = false
        statusText.text = getString(R.string.undone_count, restored)
    }

    override fun onDestroy() {
        super.onDestroy()
        textRecognizer.close()
        executor.shutdown()
    }
}

private class PreviewAdapter(
    private val items: List<PreviewItem>,
) : RecyclerView.Adapter<PreviewAdapter.ViewHolder>() {

    class ViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        val title: TextView = view.findViewById(android.R.id.text1)
        val subtitle: TextView = view.findViewById(android.R.id.text2)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): ViewHolder {
        val view = LayoutInflater.from(parent.context)
            .inflate(android.R.layout.simple_list_item_2, parent, false)
        return ViewHolder(view)
    }

    override fun onBindViewHolder(holder: ViewHolder, position: Int) {
        val item = items[position]
        holder.title.text = item.oldName
        val confPct = (item.confidence * 100).toInt()
        holder.subtitle.text = if (item.autoRename && item.proposedName != null) {
            "-> ${item.proposedName}  (${item.label}, $confPct%)"
        } else {
            "-> needs review  (${item.label}, $confPct%)"
        }
    }

    override fun getItemCount(): Int = items.size
}


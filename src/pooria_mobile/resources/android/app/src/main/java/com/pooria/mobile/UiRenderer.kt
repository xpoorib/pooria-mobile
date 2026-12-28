package com.pooria.mobile

import android.content.Context
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.io.File

/**
 * Renders a POORIA UI tree (Maps produced by lib/Mobile.pooria builders) into
 * Android views. Supported kinds: column, row, scroll, card, text, button,
 * input, checkbox, image, spacer, progress, divider.
 *
 * Layout is dp-based and weight-aware, so trees adapt to phone/tablet sizes;
 * the host also reports the screen size in the boot event's device map for
 * POORIA-side responsive decisions.
 */
class UiRenderer(
    private val context: Context,
    private val onTap: (id: String, inputs: JSONObject, longPress: Boolean) -> Unit
) {
    private val inputs = LinkedHashMap<String, View>()

    fun render(node: JSONObject): View {
        return when (node.optString("kind", "")) {
            "column" -> container(LinearLayout.VERTICAL, node)
            "row" -> container(LinearLayout.HORIZONTAL, node)
            "scroll" -> {
                val scroll = ScrollView(context)
                scroll.layoutParams = matchWrap()
                val child = node.optJSONObject("child")
                if (child != null) scroll.addView(render(child))
                scroll
            }
            "card" -> {
                val card = LinearLayout(context)
                card.orientation = LinearLayout.VERTICAL
                val padding = dp(12)
                card.setPadding(padding, padding, padding, padding)
                val background = GradientDrawable()
                background.shape = GradientDrawable.RECTANGLE
                background.cornerRadius = dp(12).toFloat()
                background.setColor(Color.WHITE)
                card.background = background
                card.elevation = dp(3).toFloat()
                card.layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    val margin = dp(4)
                    setMargins(margin, margin, margin, margin)
                }
                val child = node.optJSONObject("child")
                if (child != null) card.addView(render(child))
                card
            }
            "text" -> textView(node)
            "button" -> button(node)
            "input" -> input(node)
            "checkbox" -> checkbox(node)
            "image" -> image(node)
            "spacer" -> View(context).apply {
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(node.optInt("height", 8))
                )
            }
            "divider" -> View(context).apply {
                setBackgroundColor(Color.parseColor("#BDBDBD"))
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, dp(1)
                )
            }
            "progress" -> ProgressBar(
                context, null, android.R.attr.progressBarStyleHorizontal
            ).apply {
                max = 100
                progress = node.optInt("value", 0)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }
            else -> TextView(context).apply {
                text = "[unknown UI node: ${node.optString("kind", "(missing)")}]"
                setTextColor(Color.RED)
            }
        }
    }

    private fun container(orientation: Int, node: JSONObject): LinearLayout {
        val layout = LinearLayout(context)
        layout.orientation = orientation
        val padding = dp(node.optInt("padding", 16))
        layout.setPadding(padding, padding, padding, padding)
        val children = node.optJSONArray("children") ?: return layout
        for (i in 0 until children.length()) {
            val child = children.optJSONObject(i) ?: continue
            val childView = render(child)
            val weight = child.optDouble("weight", 0.0).toFloat()
            val params = if (orientation == LinearLayout.VERTICAL) {
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT, weight
                )
            } else {
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT, weight
                )
            }
            childView.layoutParams = params
            layout.addView(childView)
        }
        return layout
    }

    private fun textView(node: JSONObject): TextView {
        val view = TextView(context)
        view.text = node.optString("text", "")
        val size = node.optDouble("size", 18.0).toFloat()
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
        node.optString("color", "").takeIf { it.isNotEmpty() }?.let { hex ->
            try {
                view.setTextColor(Color.parseColor(hex))
            } catch (e: Exception) {
                // keep default color on malformed values
            }
        }
        if (node.optBoolean("bold", false)) view.setTypeface(view.typeface, android.graphics.Typeface.BOLD)
        if (node.optBoolean("gravity_center", false)) view.gravity = Gravity.CENTER
        return view
    }

    private fun button(node: JSONObject): Button {
        val view = Button(context)
        view.text = node.optString("label", "")
        val id = node.optString("id", "")
        view.setOnClickListener { onTap(id, collectInputs(), false) }
        view.setOnLongClickListener {
            onTap(id, collectInputs(), true)
            true
        }
        return view
    }

    private fun input(node: JSONObject): EditText {
        val view = EditText(context)
        view.hint = node.optString("label", "")
        view.setText(node.optString("value", ""))
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
        if (!node.optBoolean("multiline", false)) {
            view.setSingleLine(true)
        } else {
            view.minLines = 3
            view.gravity = Gravity.TOP
        }
        val id = node.optString("id", "")
        if (id.isNotEmpty()) inputs[id] = view
        return view
    }

    private fun checkbox(node: JSONObject): CheckBox {
        val view = CheckBox(context)
        view.text = node.optString("label", "")
        view.isChecked = node.optBoolean("checked", false)
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
        val id = node.optString("id", "")
        if (id.isNotEmpty()) inputs[id] = view
        return view
    }

    private fun image(node: JSONObject): View {
        val src = node.optString("src", "")
        val view = ImageView(context)
        view.scaleType = ImageView.ScaleType.CENTER_CROP
        view.layoutParams = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(240)
        )
        val bitmap = try {
            when {
                src.startsWith("content://") ->
                    context.contentResolver.openInputStream(Uri.parse(src))?.use {
                        BitmapFactory.decodeStream(it)
                    }
                src.startsWith("http://") || src.startsWith("https://") -> null
                src.isEmpty() -> null
                else -> {
                    val file = File(src)
                    if (file.exists()) BitmapFactory.decodeFile(src) else null
                }
            }
        } catch (e: Exception) {
            null
        }
        if (bitmap != null) {
            view.setImageBitmap(bitmap)
            return view
        }
        // Remote images are reported honestly instead of silently failing:
        // HTTP fetching belongs to the http.request effect.
        val label = TextView(context)
        label.text = if (src.startsWith("http")) {
            "[remote image: fetch with the http.request effect first]"
        } else {
            "[image unavailable: $src]"
        }
        label.setTextColor(Color.GRAY)
        return label
    }

    fun collectInputs(): JSONObject {
        val out = JSONObject()
        for ((id, view) in inputs) {
            when (view) {
                is EditText -> out.put(id, view.text.toString())
                is CheckBox -> out.put(id, view.isChecked)
            }
        }
        return out
    }

    private fun matchWrap(): LinearLayout.LayoutParams = LinearLayout.LayoutParams(
        LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT
    )

    private fun dp(value: Int): Int {
        val density = context.resources.displayMetrics.density
        return (value * density).toInt()
    }
}

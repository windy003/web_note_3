package com.windy.todowear

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.wear.compose.material.MaterialTheme
import com.windy.todowear.ui.TodoColors
import com.windy.todowear.ui.TodoScreen

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colors = TodoColors) {
                val viewModel: TodoViewModel = viewModel()
                val state by viewModel.state.collectAsStateWithLifecycle()
                TodoScreen(state = state, onRefresh = viewModel::refresh)
            }
        }
    }
}

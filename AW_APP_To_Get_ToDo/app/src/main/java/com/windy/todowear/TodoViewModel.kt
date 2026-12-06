package com.windy.todowear

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.windy.todowear.data.TodoApi
import com.windy.todowear.data.TodoNote
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

sealed interface TodoUiState {
    data object Loading : TodoUiState
    data class Success(val note: TodoNote) : TodoUiState
    data class Error(val message: String) : TodoUiState
}

class TodoViewModel : ViewModel() {

    private val _state = MutableStateFlow<TodoUiState>(TodoUiState.Loading)
    val state: StateFlow<TodoUiState> = _state.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        _state.value = TodoUiState.Loading
        viewModelScope.launch {
            _state.value = try {
                TodoUiState.Success(TodoApi.fetchTodo(BuildConfig.API_BASE_URL))
            } catch (e: Exception) {
                TodoUiState.Error(e.message ?: "加载失败")
            }
        }
    }
}

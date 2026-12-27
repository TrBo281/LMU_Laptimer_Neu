package com.lmulaptimer.neu

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.ui.LmuApp
import com.lmulaptimer.neu.ui.LmuTheme

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Live dashboard: keep the screen on while the app is in front.
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val repo = Repo(applicationContext)
        setContent {
            LmuTheme {
                LmuApp(repo)
            }
        }
    }
}

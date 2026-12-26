package com.lmulaptimer.neu

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.ui.LmuApp
import com.lmulaptimer.neu.ui.LmuTheme

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val repo = Repo(applicationContext)
        setContent {
            LmuTheme {
                LmuApp(repo)
            }
        }
    }
}

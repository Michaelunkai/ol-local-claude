package __APP_PKG__;

import static org.junit.Assert.assertTrue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

import org.junit.Test;

/** JVM tests for the web UI files. Gradle runs with app/ as the working directory. */
public class WebAppTest {

    private static String read(String path) throws Exception {
        return new String(Files.readAllBytes(Paths.get(path)), StandardCharsets.UTF_8);
    }

    @Test
    public void indexHasAppHeadingAndList() throws Exception {
        String html = read("src/main/assets/www/index.html");
        assertTrue("index.html must show the app title as <h1>", html.contains("<h1>__APP_NAME__</h1>"));
        assertTrue("index.html must have the item list", html.contains("id=\"item-list\""));
        assertTrue("index.html must load app.js as a module", html.contains("src=\"app.js\""));
    }

    @Test
    public void logicModuleExists() throws Exception {
        String logic = read("src/main/assets/www/logic.mjs");
        assertTrue("logic.mjs must export addItem", logic.contains("export function addItem"));
    }
}

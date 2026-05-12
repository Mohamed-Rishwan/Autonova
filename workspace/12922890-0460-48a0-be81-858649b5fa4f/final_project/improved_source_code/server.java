import java.io.*;
import java.net.*;

public class Server {
    public static void main(String[] args) throws Exception {
        ServerSocket server = new ServerSocket(8080);
        Socket socket = server.accept();

        BufferedReader in = new BufferedReader(
            new InputStreamReader(socket.getInputStream())
        );

        String input = in.readLine();

        try (FileWriter fw = new FileWriter("data.txt", true)) {
            fw.write(input + "\n");
        }

        try {
            Process sentimentProcess = Runtime.getRuntime().exec("python sentiment.py " + input);
            sentimentProcess.waitFor();

            Process process = Runtime.getRuntime().exec("process " + input);
            process.waitFor();
        } catch (IOException | InterruptedException e) {
            System.err.println("Error executing process: " + e.getMessage());
        }

        socket.close();
        server.close();
    }
}